"""Serialized Windows UI Automation execution on one dedicated COM MTA thread."""

from __future__ import annotations

import ctypes
import os
import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import TypeVar

_Result = TypeVar("_Result")
_WorkItem = tuple[Callable[[], object], Future[object]]


class WindowsUiAutomationExecutorError(RuntimeError):
    """The local UI Automation execution thread could not be started safely."""


class WindowsUiAutomationExecutor:
    """Run trusted adapter operations serially on a persistent COM MTA thread.

    This boundary keeps UI Automation and packaged-app activation off FastAPI's
    request threads. It is an in-process executor, not an authorization boundary.
    Callers must continue to enforce device ownership, grants, approvals, target
    identity, and cancellation before submitting an operation.
    """

    def __init__(self, *, thread_name: str = "aster-windows-uia") -> None:
        self._thread_name = thread_name
        self._items: queue.Queue[_WorkItem | None] = queue.Queue()
        self._guard = threading.Lock()
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._startup_error: WindowsUiAutomationExecutorError | None = None
        self._closed = False
        self._ole32 = None

    @property
    def thread_id(self) -> int | None:
        return self._thread_id

    def execute(self, operation: Callable[[], _Result]) -> _Result:
        """Execute an internal operation on the UIA thread and return its result."""
        if threading.get_ident() == self._thread_id:
            return operation()

        self._ensure_started()
        with self._guard:
            if self._closed:
                raise WindowsUiAutomationExecutorError("Windows executor is closed")
            future: Future[object] = Future()
            self._items.put((operation, future))
        return future.result()  # type: ignore[return-value]

    def close(self, *, timeout: float = 2.0) -> None:
        """Stop accepting work and let queued operations finish before shutdown."""
        with self._guard:
            if self._closed:
                return
            self._closed = True
            thread = self._thread
            if thread is not None:
                self._items.put(None)
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)

    def _ensure_started(self) -> None:
        with self._guard:
            if self._closed:
                raise WindowsUiAutomationExecutorError("Windows executor is closed")
            if self._thread is None:
                self._thread = threading.Thread(
                    target=self._run,
                    name=self._thread_name,
                    daemon=True,
                )
                self._thread.start()
        if not self._ready.wait(timeout=5):
            raise WindowsUiAutomationExecutorError("Windows executor startup timed out")
        if self._startup_error is not None:
            raise self._startup_error

    def _run(self) -> None:
        self._thread_id = threading.get_ident()
        try:
            self._initialize_com_mta()
        except WindowsUiAutomationExecutorError as exc:
            self._startup_error = exc
            self._ready.set()
            return
        self._ready.set()
        try:
            while True:
                item = self._items.get()
                if item is None:
                    return
                operation, future = item
                try:
                    if future.set_running_or_notify_cancel():
                        try:
                            future.set_result(operation())
                        except BaseException as exc:
                            future.set_exception(exc)
                finally:
                    # Do not keep adapter instances alive while the worker waits.
                    del operation, future, item
        finally:
            if self._ole32 is not None:
                self._ole32.CoUninitialize()

    def _initialize_com_mta(self) -> None:
        if os.name != "nt":
            return
        try:
            ole32 = ctypes.OleDLL("ole32")
            ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            ole32.CoInitializeEx.restype = ctypes.c_long
            ole32.CoUninitialize.argtypes = []
            ole32.CoUninitialize.restype = None
            result = int(ole32.CoInitializeEx(None, 0x0))  # COINIT_MULTITHREADED
            if result < 0:
                raise WindowsUiAutomationExecutorError(
                    "Windows executor could not initialize its COM MTA"
                )
            self._ole32 = ole32
        except WindowsUiAutomationExecutorError:
            raise
        except Exception as exc:
            raise WindowsUiAutomationExecutorError(
                "Windows executor could not initialize its COM MTA"
            ) from exc
