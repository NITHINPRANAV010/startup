"""Minimal Windows UI Automation tools for the Milestone 7A Notepad slice."""

from __future__ import annotations

import ctypes
import hashlib
import os
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import wraps
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field

from aster_backend.tools import ToolContext, ToolInput, ToolSpec
from aster_backend.windows_executor import (
    WindowsUiAutomationExecutor,
    WindowsUiAutomationExecutorError,
)

EMERGENCY_STOP_HOTKEY = "Ctrl+Alt+F12"


class OpenNotepadInput(ToolInput):
    application: Literal["notepad"] = "notepad"


class ObserveNotepadInput(ToolInput):
    application: Literal["notepad"] = "notepad"
    target_id: str = Field(min_length=32, max_length=64)
    document_id: str = Field(min_length=32, max_length=32)


class PrepareNotepadTextInput(ToolInput):
    application: Literal["notepad"] = "notepad"
    target_id: str = Field(min_length=32, max_length=64)
    document_id: str = Field(min_length=32, max_length=32)
    window_title: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=2000)


class ComputerUseError(ValueError):
    """Safe, user-displayable local Computer Use failure code."""


NOTEPAD_AUMID = "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"
_APPLICATION_ACTIVATION_MANAGER_CLSID = "{45BA127D-10A8-46EA-8AB7-56EA9078943C}"
_APPLICATION_ACTIVATION_MANAGER_IID = "{2E941141-7F97-4756-BA1D-9DECDE894A3D}"


class _PackagedNotepadUnavailable(Exception):
    """The packaged Notepad AUMID is not registered, so use classic Notepad."""


def _uia_thread(method):
    """Keep production UI Automation calls on the adapter's stable MTA thread."""

    @wraps(method)
    def run(self, *args, **kwargs):
        try:
            return self._uia_executor.execute(lambda: method(self, *args, **kwargs))
        except WindowsUiAutomationExecutorError as exc:
            raise ComputerUseError("computer_use_uia_initialization_failed") from exc

    return run


def _activate_packaged_notepad_process() -> int:
    """Activate packaged Notepad and return the process ID of the app instance."""
    try:
        from ctypes import POINTER, c_long, c_ulong, c_wchar_p

        from comtypes import CLSCTX_LOCAL_SERVER, COMMETHOD, GUID, IUnknown
        from comtypes.client import CreateObject
    except ImportError as exc:
        raise _PackagedNotepadUnavailable from exc

    class IApplicationActivationManager(IUnknown):
        _iid_ = GUID(_APPLICATION_ACTIVATION_MANAGER_IID)
        _methods_ = [
            COMMETHOD(
                [],
                c_long,
                "ActivateApplication",
                (["in"], c_wchar_p, "app_user_model_id"),
                (["in"], c_wchar_p, "arguments"),
                (["in"], c_ulong, "options"),
                (["out"], POINTER(c_ulong), "process_id"),
            )
        ]

    try:
        manager = CreateObject(
            _APPLICATION_ACTIVATION_MANAGER_CLSID,
            interface=IApplicationActivationManager,
            clsctx=CLSCTX_LOCAL_SERVER,
        )
        process_id = manager.ActivateApplication(NOTEPAD_AUMID, "", 0)
    except Exception as exc:
        raw_hresult = getattr(exc, "hresult", None)
        if raw_hresult is None and exc.args:
            raw_hresult = exc.args[0]
        try:
            hresult = int(raw_hresult) & 0xFFFFFFFF
        except (TypeError, ValueError):
            hresult = None
        if hresult in {0x80070002, 0x80070490, 0x80040154}:
            raise _PackagedNotepadUnavailable from exc
        raise ComputerUseError("computer_use_notepad_activation_failed") from exc

    if isinstance(process_id, tuple) and len(process_id) == 1:
        process_id = process_id[0]
    try:
        process_id = int(process_id)
    except (TypeError, ValueError) as exc:
        raise ComputerUseError("computer_use_notepad_activation_failed") from exc
    if process_id <= 0:
        raise ComputerUseError("computer_use_notepad_activation_failed")
    return process_id


@dataclass(frozen=True)
class _NativeNotepadWindow:
    handle: int
    process_id: int
    visible: bool


@dataclass(frozen=True)
class _ManualNotepadCandidate:
    candidate_id: str
    user_id: str
    process_id: int
    window_handle: int
    window_title: str
    editor_runtime_id: tuple[int, ...]
    tab_count: int
    selected_tab_runtime_id: tuple[int, ...] | None
    selected_tab_title: str | None
    expires_at: float


@dataclass(frozen=True)
class _NotepadTarget:
    target_id: str
    document_id: str
    user_id: str
    task_id: str
    process_id: int
    window_handle: int
    window_title: str
    editor_runtime_id: tuple[int, ...]
    tab_count: int
    selected_tab_runtime_id: tuple[int, ...] | None
    selected_tab_title: str | None
    expires_at: float


class WindowsEmergencyStop:
    """Local Ctrl+Alt+F12 stop signal that does not depend on an API request."""

    _hotkey_id = 0xA57E

    def __init__(self, on_stop: Callable[[], None] | None = None) -> None:
        self._on_stop = on_stop
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._stopped = threading.Event()
        self._stopped.set()
        self._error: str | None = None
        self._guard = threading.Lock()

    @property
    def is_stopped(self) -> bool:
        return self._stopped.is_set()

    def activate(self) -> None:
        if os.name != "nt":
            raise ComputerUseError("computer_use_windows_only")
        with self._guard:
            if self._thread and self._thread.is_alive() and not self.is_stopped:
                return
            self._shutdown_listener()
            self._stopped.clear()
            self._ready.clear()
            self._error = None
            self._thread = threading.Thread(
                target=self._listen, name="aster-local-emergency-stop", daemon=True
            )
            self._thread.start()
        if not self._ready.wait(3) or self._error:
            self.deactivate()
            raise ComputerUseError("computer_use_emergency_stop_unavailable")

    def deactivate(self) -> None:
        self._stopped.set()
        with self._guard:
            self._shutdown_listener()

    def emergency_stop(self) -> None:
        self._stopped.set()
        with self._guard:
            self._shutdown_listener()

    def _shutdown_listener(self) -> None:
        thread = self._thread
        thread_id = self._thread_id
        if thread and thread.is_alive() and thread_id is not None and os.name == "nt":
            try:
                ctypes.windll.user32.PostThreadMessageW(thread_id, 0x0012, 0, 0)
            except Exception:
                pass
            if thread is not threading.current_thread():
                thread.join(timeout=1)
        self._thread = None
        self._thread_id = None

    def _listen(self) -> None:
        if os.name != "nt":
            self._error = "computer_use_windows_only"
            self._ready.set()
            return
        import ctypes.wintypes as wintypes

        class Point(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

        class Message(ctypes.Structure):
            _fields_ = [
                ("hwnd", wintypes.HWND),
                ("message", wintypes.UINT),
                ("wParam", wintypes.WPARAM),
                ("lParam", wintypes.LPARAM),
                ("time", wintypes.DWORD),
                ("pt", Point),
            ]

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = int(kernel32.GetCurrentThreadId())
        message = Message()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
        modifiers = 0x0002 | 0x0001 | 0x4000  # MOD_CONTROL | MOD_ALT | MOD_NOREPEAT
        if not user32.RegisterHotKey(None, self._hotkey_id, modifiers, 0x7B):  # VK_F12
            self._error = "computer_use_emergency_stop_unavailable"
            self._ready.set()
            return
        self._ready.set()
        try:
            while True:
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result <= 0:
                    break
                if message.message == 0x0312 and message.wParam == self._hotkey_id:
                    self._stopped.set()
                    break
        finally:
            user32.UnregisterHotKey(None, self._hotkey_id)
            self._stopped.set()
            if self._on_stop is not None:
                self._on_stop()


class WindowsNotepadAdapter:
    """Operate only on Notepad windows opened and bound by this adapter instance."""

    _action_lock = threading.Lock()
    _candidate_stability_seconds = 0.35

    def __init__(self) -> None:
        self._targets: dict[str, _NotepadTarget] = {}
        self._manual_candidates: dict[str, _ManualNotepadCandidate] = {}
        self._selected_manual_candidate_by_user: dict[str, str] = {}
        self._targets_lock = threading.RLock()
        self._uia_executor = WindowsUiAutomationExecutor()
        self.emergency_stop = WindowsEmergencyStop(self._invalidate_targets)

    def _invalidate_targets(self) -> None:
        with self._targets_lock:
            self._targets.clear()
            self._manual_candidates.clear()
            self._selected_manual_candidate_by_user.clear()

    @staticmethod
    def _is_windows() -> bool:
        return os.name == "nt"

    def _prune_targets(self) -> None:
        now = time.monotonic()
        with self._targets_lock:
            expired = [
                target_id for target_id, target in self._targets.items() if target.expires_at <= now
            ]
            for target_id in expired:
                self._targets.pop(target_id, None)
            expired_candidates = [
                candidate_id
                for candidate_id, candidate in self._manual_candidates.items()
                if candidate.expires_at <= now
            ]
            for candidate_id in expired_candidates:
                self._manual_candidates.pop(candidate_id, None)
            for user_id, candidate_id in list(self._selected_manual_candidate_by_user.items()):
                if candidate_id not in self._manual_candidates:
                    self._selected_manual_candidate_by_user.pop(user_id, None)

    @property
    def control_active(self) -> bool:
        return not self.emergency_stop.is_stopped

    def activate_control(self) -> None:
        self.emergency_stop.activate()

    def close(self) -> None:
        """Clear local control state and stop the UIA worker during shutdown."""
        try:
            self.deactivate_control()
        finally:
            self._uia_executor.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    @_uia_thread
    def validate_runtime(self) -> None:
        if not self._is_windows():
            raise ComputerUseError("computer_use_windows_only")
        try:
            if ctypes.windll.shell32.IsUserAnAdmin():
                raise ComputerUseError("computer_use_administrator_not_allowed")
        except ComputerUseError:
            raise
        except Exception as exc:
            raise ComputerUseError("computer_use_runtime_unavailable") from exc
        self._desktop()

    def deactivate_control(self) -> None:
        self.emergency_stop.deactivate()
        with self._targets_lock:
            self._targets.clear()

    @staticmethod
    def _desktop():
        if os.name != "nt":
            raise ComputerUseError("computer_use_windows_only")
        try:
            from pywinauto import Desktop
        except ImportError as exc:
            raise ComputerUseError("computer_use_pywinauto_unavailable") from exc
        return Desktop(backend="uia")

    @staticmethod
    def _editor(window):
        editors = []
        for control_type, accepted_classes in (
            ("Edit", {"edit"}),
            ("Document", {"richeditd2dpt"}),
        ):
            for control in window.descendants(control_type=control_type):
                class_name = str(getattr(control.element_info, "class_name", "") or "")
                if (
                    class_name.casefold() in accepted_classes
                    and control.is_visible()
                    and control.is_enabled()
                ):
                    editors.append(control)
        if len(editors) != 1:
            raise ComputerUseError("computer_use_notepad_editor_unavailable")
        editor = editors[0]
        if str(getattr(editor.element_info, "class_name", "")).casefold() == "richeditd2dpt":
            try:
                if editor.iface_value.CurrentIsReadOnly:
                    raise ComputerUseError("computer_use_notepad_editor_read_only")
            except ComputerUseError:
                raise
            except Exception as exc:
                raise ComputerUseError("computer_use_notepad_editor_unavailable") from exc
        return editor

    @staticmethod
    def _control_type(editor) -> str:
        return str(getattr(editor.element_info, "control_type", "Edit") or "Edit")

    @staticmethod
    def _read_text(editor) -> str:
        try:
            value = editor.iface_value.CurrentValue
        except Exception:
            try:
                value = editor.get_value()
            except Exception:
                value = editor.window_text()
        return value if isinstance(value, str) else ""

    @staticmethod
    def _write_text(editor, text: str) -> None:
        setter = getattr(editor, "set_edit_text", None)
        if callable(setter):
            setter(text)
            return
        try:
            value_pattern = editor.iface_value
            if value_pattern.CurrentIsReadOnly:
                raise ComputerUseError("computer_use_notepad_editor_read_only")
            value_pattern.SetValue(text)
        except ComputerUseError:
            raise
        except Exception as exc:
            raise ComputerUseError("computer_use_outcome_unknown") from exc

    @staticmethod
    def _editor_runtime_id(editor) -> tuple[int, ...]:
        try:
            value = editor.element_info.runtime_id
            result = tuple(int(part) for part in value) if value else ()
            if not result:
                raise ValueError("UI Automation returned an empty runtime identity")
            return result
        except ValueError as exc:
            raise ComputerUseError("computer_use_document_identity_unavailable") from exc
        except Exception as exc:
            raise ComputerUseError("computer_use_document_identity_unavailable") from exc

    @staticmethod
    def _tab_snapshot(window) -> tuple[int, tuple[int, ...] | None, str | None]:
        try:
            tabs = [tab for tab in window.descendants(control_type="TabItem") if tab.is_visible()]
            selected = [tab for tab in tabs if tab.is_selected()]
            if tabs and len(selected) != 1:
                raise ComputerUseError("computer_use_document_identity_unavailable")
            if not selected:
                return len(tabs), None, None
            tab = selected[0]
            runtime_id = WindowsNotepadAdapter._editor_runtime_id(tab)
            return len(tabs), runtime_id, tab.window_text()
        except ComputerUseError:
            raise
        except Exception as exc:
            raise ComputerUseError("computer_use_document_identity_unavailable") from exc

    @staticmethod
    def _foreground_handle() -> int:
        if os.name != "nt":
            return 0
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        return int(user32.GetForegroundWindow() or 0)

    @staticmethod
    def _native_notepad_windows() -> tuple[_NativeNotepadWindow, ...]:
        """Return a native top-level HWND snapshot without relying on UIA enumeration.

        Packaged Notepad may add a top-level window before its UIA provider exposes
        that window through Desktop.windows(). HWND/PID snapshots are therefore the
        source of truth for deciding which windows appeared during activation. UIA
        is still used to inspect the exact handle and its document before binding.
        """
        if os.name != "nt":
            raise ComputerUseError("computer_use_windows_only")
        import ctypes.wintypes as wintypes

        user32 = ctypes.windll.user32
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        windows: list[_NativeNotepadWindow] = []

        def visit(hwnd: int, _parameter: int) -> bool:
            buffer = ctypes.create_unicode_buffer(256)
            is_notepad = user32.GetClassNameW(hwnd, buffer, len(buffer)) and (
                buffer.value.casefold() == "notepad"
            )
            if is_notepad:
                process_id = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
                windows.append(
                    _NativeNotepadWindow(
                        handle=int(hwnd),
                        process_id=int(process_id.value),
                        visible=bool(user32.IsWindowVisible(hwnd)),
                    )
                )
            return True

        callback = callback_type(visit)
        if not user32.EnumWindows(callback, 0):
            raise ComputerUseError("computer_use_window_enumeration_failed")
        return tuple(windows)

    @_uia_thread
    def open_notepad(
        self,
        context: ToolContext,
        authorization_is_active: Callable[[ToolContext], bool],
    ) -> dict:
        if not self.control_active:
            raise ComputerUseError("computer_use_emergency_stopped")
        if not authorization_is_active(context):
            raise ComputerUseError("computer_use_session_expired_or_cancelled")
        if not self._action_lock.acquire(timeout=1):
            raise ComputerUseError("computer_use_device_busy")
        try:
            return self._open_notepad_locked(context, authorization_is_active)
        finally:
            self._action_lock.release()

    @staticmethod
    def _launch_notepad_process(executable: Path) -> int:
        try:
            return _activate_packaged_notepad_process()
        except _PackagedNotepadUnavailable:
            try:
                from pywinauto.application import Application
            except ImportError as exc:
                raise ComputerUseError("computer_use_pywinauto_unavailable") from exc
            try:
                return Application(backend="uia").start(str(executable)).process
            except Exception as exc:
                raise ComputerUseError("computer_use_notepad_launch_failed") from exc

    def _window_for_native_identity(self, handle: int, process_id: int):
        try:
            window_spec = self._desktop().window(handle=handle)
            window_spec.wait("visible enabled", timeout=0.5)
            window = window_spec.wrapper_object()
        except Exception as exc:
            raise ComputerUseError("computer_use_notepad_unavailable") from exc
        if (
            int(window.handle) != handle
            or int(getattr(window.element_info, "process_id", -1)) != process_id
            or not window.is_visible()
            or not window.is_enabled()
        ):
            raise ComputerUseError("computer_use_target_changed")
        return window

    @_uia_thread
    def list_manual_targets(self, user_id: str) -> list[dict[str, object]]:
        """List only blank, single-document Notepad windows for explicit user choice."""
        if not self.control_active:
            raise ComputerUseError("computer_use_emergency_stopped")
        self._prune_targets()
        candidates: list[_ManualNotepadCandidate] = []
        for native_window in self._native_notepad_windows():
            if not native_window.visible:
                continue
            try:
                window = self._window_for_native_identity(
                    native_window.handle, native_window.process_id
                )
                editor = self._editor(window)
                if self._read_text(editor) != "":
                    continue
                tab_count, selected_tab_runtime_id, selected_tab_title = self._tab_snapshot(window)
                if tab_count > 1:
                    continue
                candidates.append(
                    _ManualNotepadCandidate(
                        candidate_id=secrets.token_urlsafe(32),
                        user_id=user_id,
                        process_id=native_window.process_id,
                        window_handle=native_window.handle,
                        window_title=window.window_text(),
                        editor_runtime_id=self._editor_runtime_id(editor),
                        tab_count=tab_count,
                        selected_tab_runtime_id=selected_tab_runtime_id,
                        selected_tab_title=selected_tab_title,
                        expires_at=time.monotonic() + 120,
                    )
                )
            except ComputerUseError:
                # Unavailable, nonblank, or ambiguous windows are omitted.
                continue
        with self._targets_lock:
            for candidate_id, candidate in list(self._manual_candidates.items()):
                if candidate.user_id == user_id:
                    self._manual_candidates.pop(candidate_id, None)
            self._selected_manual_candidate_by_user.pop(user_id, None)
            self._manual_candidates.update(
                {candidate.candidate_id: candidate for candidate in candidates}
            )
        return [
            {
                "candidate_id": candidate.candidate_id,
                "window_id": candidate.window_handle,
                "window_title": candidate.window_title,
                "tab_title": candidate.selected_tab_title or "Untitled document",
                "tab_count": candidate.tab_count,
            }
            for candidate in candidates
        ]

    @_uia_thread
    def select_manual_target(self, user_id: str, candidate_id: str) -> dict[str, object]:
        """Record one explicit, short-lived selection after rechecking blank state."""
        self._prune_targets()
        with self._targets_lock:
            candidate = self._manual_candidates.get(candidate_id)
        if (
            candidate is None
            or candidate.user_id != user_id
            or candidate.expires_at <= time.monotonic()
        ):
            raise ComputerUseError("computer_use_manual_target_expired_or_unowned")
        window = self._window_for_native_identity(candidate.window_handle, candidate.process_id)
        editor = self._editor(window)
        tab_count, selected_tab_runtime_id, selected_tab_title = self._tab_snapshot(window)
        if (
            self._read_text(editor) != ""
            or self._editor_runtime_id(editor) != candidate.editor_runtime_id
            or tab_count != candidate.tab_count
            or selected_tab_runtime_id != candidate.selected_tab_runtime_id
            or selected_tab_title != candidate.selected_tab_title
        ):
            raise ComputerUseError("computer_use_manual_target_changed")
        candidate = replace(candidate, expires_at=time.monotonic() + 120)
        with self._targets_lock:
            self._manual_candidates[candidate_id] = candidate
            self._selected_manual_candidate_by_user[user_id] = candidate_id
        return {
            "selected": True,
            "window_id": candidate.window_handle,
            "window_title": candidate.window_title,
            "tab_title": candidate.selected_tab_title or "Untitled document",
            "expires_in_seconds": 120,
        }

    def _bind_task_target(
        self,
        *,
        context: ToolContext,
        window,
        process_id: int,
        editor,
        manually_selected: bool,
    ) -> dict[str, object]:
        if self._read_text(editor) != "":
            raise ComputerUseError("computer_use_notepad_not_blank")
        tab_count, selected_tab_runtime_id, selected_tab_title = self._tab_snapshot(window)
        if tab_count > 1:
            raise ComputerUseError("computer_use_multiple_documents_unsupported")
        target_id = secrets.token_urlsafe(32)
        document_id = uuid4().hex
        title = window.window_text()
        target = _NotepadTarget(
            target_id=target_id,
            document_id=document_id,
            user_id=context.user_id,
            task_id=context.task_id,
            process_id=int(process_id),
            window_handle=int(window.handle),
            window_title=title,
            editor_runtime_id=self._editor_runtime_id(editor),
            tab_count=tab_count,
            selected_tab_runtime_id=selected_tab_runtime_id,
            selected_tab_title=selected_tab_title,
            expires_at=time.monotonic() + 900,
        )
        with self._targets_lock:
            self._targets[target_id] = target
        return {
            "provider": "windows_uia",
            "application": "Notepad",
            "target_id": target_id,
            "document_id": document_id,
            "window_title": title,
            "document_blank": True,
            "launched_by_aster": not manually_selected,
            "manually_selected": manually_selected,
            "control_types": [self._control_type(editor)],
            "simulated": False,
        }

    def _open_notepad_locked(
        self,
        context: ToolContext,
        authorization_is_active: Callable[[ToolContext], bool],
    ) -> dict:
        self._prune_targets()
        with self._targets_lock:
            if any(
                target.user_id == context.user_id and target.task_id == context.task_id
                for target in self._targets.values()
            ):
                raise ComputerUseError("computer_use_task_target_exists")
            selected_candidate_id = self._selected_manual_candidate_by_user.pop(
                context.user_id, None
            )
            selected_candidate = (
                self._manual_candidates.pop(selected_candidate_id, None)
                if selected_candidate_id
                else None
            )
        if selected_candidate is not None:
            if selected_candidate.user_id != context.user_id:
                raise ComputerUseError("computer_use_manual_target_expired_or_unowned")
            window = self._window_for_native_identity(
                selected_candidate.window_handle, selected_candidate.process_id
            )
            editor = self._editor(window)
            tab_count, selected_tab_runtime_id, selected_tab_title = self._tab_snapshot(window)
            if (
                self._read_text(editor) != ""
                or window.window_text() != selected_candidate.window_title
                or self._editor_runtime_id(editor) != selected_candidate.editor_runtime_id
                or tab_count != selected_candidate.tab_count
                or selected_tab_runtime_id != selected_candidate.selected_tab_runtime_id
                or selected_tab_title != selected_candidate.selected_tab_title
            ):
                raise ComputerUseError("computer_use_manual_target_changed")
            if not self.control_active or not authorization_is_active(context):
                raise ComputerUseError("computer_use_session_expired_or_cancelled")
            return self._bind_task_target(
                context=context,
                window=window,
                process_id=selected_candidate.process_id,
                editor=editor,
                manually_selected=True,
            )
        executable = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "notepad.exe"
        if not executable.is_file():
            raise ComputerUseError("computer_use_notepad_not_found")
        # UIA enumeration can lag behind the native window manager. Take the
        # before snapshot from EnumWindows so a late UIA result cannot make an
        # older Notepad window look newly launched by this task.
        preexisting_handles = {window.handle for window in self._native_notepad_windows()}
        # The activation manager's returned PID can be a short-lived activation
        # broker. Packaged Notepad may create its HWND in a different, already
        # running Notepad process. Use activation only to request the launch.
        # The unique native HWND delta below is the candidate, and its own PID
        # must then agree with UI Automation for that exact HWND.
        self._launch_notepad_process(executable)
        deadline = time.monotonic() + 10
        candidate_handles: list[int] = []
        stable_candidate_handle: int | None = None
        stable_candidate_process_id: int | None = None
        candidate_seen_at: float | None = None
        window = None
        candidate_process_id: int | None = None
        while time.monotonic() < deadline:
            if not self.control_active:
                raise ComputerUseError("computer_use_emergency_stopped")
            if not authorization_is_active(context):
                raise ComputerUseError("computer_use_session_expired_or_cancelled")
            candidate_handles = [
                item.handle
                for item in self._native_notepad_windows()
                if item.visible and item.handle not in preexisting_handles
            ]
            if len(candidate_handles) > 1:
                raise ComputerUseError("computer_use_new_notepad_window_ambiguous")
            if len(candidate_handles) == 1:
                current_handle = candidate_handles[0]
                current_candidates = [
                    item
                    for item in self._native_notepad_windows()
                    if item.visible and item.handle == current_handle
                ]
                if len(current_candidates) != 1:
                    stable_candidate_handle = None
                    stable_candidate_process_id = None
                    candidate_seen_at = None
                    time.sleep(0.1)
                    continue
                current_process_id = current_candidates[0].process_id
                if (
                    current_handle != stable_candidate_handle
                    or current_process_id != stable_candidate_process_id
                ):
                    stable_candidate_handle = current_handle
                    stable_candidate_process_id = current_process_id
                    candidate_seen_at = time.monotonic()
                elif (
                    candidate_seen_at is not None
                    and time.monotonic() - candidate_seen_at >= self._candidate_stability_seconds
                ):
                    try:
                        # Resolve this exact HWND directly. Desktop.windows() may
                        # still omit it while the packaged app's UIA provider starts.
                        window_spec = self._desktop().window(handle=current_handle)
                        window_spec.wait("visible enabled", timeout=0.2)
                        window = window_spec.wrapper_object()
                        candidate_process_id = current_process_id
                        latest = [
                            item
                            for item in self._native_notepad_windows()
                            if item.visible and item.handle not in preexisting_handles
                        ]
                        if len(latest) > 1:
                            raise ComputerUseError("computer_use_new_notepad_window_ambiguous")
                        if latest != [
                            _NativeNotepadWindow(
                                handle=current_handle,
                                process_id=current_process_id,
                                visible=True,
                            )
                        ]:
                            window = None
                            candidate_process_id = None
                            stable_candidate_handle = None
                            stable_candidate_process_id = None
                            candidate_seen_at = None
                    except ComputerUseError:
                        raise
                    except Exception:
                        window = None
            else:
                stable_candidate_handle = None
                stable_candidate_process_id = None
                candidate_seen_at = None
            if window is not None:
                break
            time.sleep(0.1)
        if window is None:
            raise ComputerUseError("computer_use_new_notepad_window_unavailable")
        try:
            if int(window.handle) != candidate_handles[0]:
                raise ComputerUseError("computer_use_target_changed")
            if (
                candidate_process_id is None
                or int(getattr(window.element_info, "process_id", -1)) != candidate_process_id
            ):
                raise ComputerUseError("computer_use_target_changed")
            window.wait("visible enabled", timeout=3)
            editor = self._editor(window)
        except ComputerUseError:
            raise
        except Exception as exc:
            raise ComputerUseError("computer_use_notepad_unavailable") from exc

        if not self.control_active:
            raise ComputerUseError("computer_use_emergency_stopped")
        if not authorization_is_active(context):
            raise ComputerUseError("computer_use_session_expired_or_cancelled")
        return self._bind_task_target(
            context=context,
            window=window,
            process_id=candidate_process_id,
            editor=editor,
            manually_selected=False,
        )

    def _bound_window(self, target_id: str, document_id: str, context: ToolContext):
        self._prune_targets()
        with self._targets_lock:
            target = self._targets.get(target_id)
        if (
            target is None
            or target.user_id != context.user_id
            or target.task_id != context.task_id
            or target.document_id != document_id
            or target.expires_at <= time.monotonic()
        ):
            raise ComputerUseError("computer_use_target_expired_or_unowned")
        windows = [
            window
            for window in self._desktop().windows()
            if int(window.handle) == target.window_handle
        ]
        if len(windows) != 1:
            with self._targets_lock:
                self._targets.pop(target_id, None)
            raise ComputerUseError("computer_use_target_changed")
        window = windows[0]
        if (
            int(getattr(window.element_info, "process_id", -1)) != target.process_id
            or window.window_text() != target.window_title
            or not window.is_visible()
            or not window.is_enabled()
        ):
            with self._targets_lock:
                self._targets.pop(target_id, None)
            raise ComputerUseError("computer_use_target_changed")
        editor = self._editor(window)
        tab_count, selected_tab_runtime_id, selected_tab_title = self._tab_snapshot(window)
        if (
            self._editor_runtime_id(editor) != target.editor_runtime_id
            or tab_count != target.tab_count
            or selected_tab_runtime_id != target.selected_tab_runtime_id
            or selected_tab_title != target.selected_tab_title
        ):
            with self._targets_lock:
                self._targets.pop(target_id, None)
            raise ComputerUseError("computer_use_document_changed")
        return target, window, editor

    @_uia_thread
    def observe_notepad(self, target_id: str, document_id: str, context: ToolContext) -> dict:
        if not self.control_active:
            raise ComputerUseError("computer_use_emergency_stopped")
        target, window, editor = self._bound_window(target_id, document_id, context)
        text = self._read_text(editor)
        return {
            "provider": "windows_uia",
            "application": "Notepad",
            "target_id": target.target_id,
            "document_id": target.document_id,
            "window_title": target.window_title,
            "control_types": [self._control_type(editor)],
            "document_blank": text == "",
            "character_count": len(text),
            "focused": self._foreground_handle() == int(window.handle),
            "simulated": False,
        }

    @_uia_thread
    def prepare_text(
        self,
        *,
        target_id: str,
        document_id: str,
        window_title: str,
        text: str,
        context: ToolContext,
        authorization_is_active: Callable[[ToolContext], bool],
    ) -> dict:
        if not self._is_windows():
            raise ComputerUseError("computer_use_windows_only")
        if not self._action_lock.acquire(timeout=1):
            raise ComputerUseError("computer_use_device_busy")
        try:
            if not self.control_active:
                raise ComputerUseError("computer_use_emergency_stopped")
            if not authorization_is_active(context):
                raise ComputerUseError("computer_use_session_expired_or_cancelled")
            target, window, editor = self._bound_window(target_id, document_id, context)
            if window_title != target.window_title:
                raise ComputerUseError("computer_use_approval_target_changed")
            if self._read_text(editor) != "":
                raise ComputerUseError("computer_use_notepad_not_blank")
            window.set_focus()
            editor.set_focus()
            if self._foreground_handle() != target.window_handle or not editor.has_keyboard_focus():
                raise ComputerUseError("computer_use_target_not_focused")
            current_target, current_window, current_editor = self._bound_window(
                target_id, document_id, context
            )
            if (
                current_target != target
                or int(current_window.handle) != target.window_handle
                or self._foreground_handle() != target.window_handle
                or not current_editor.has_keyboard_focus()
            ):
                raise ComputerUseError("computer_use_target_not_focused")
            if self._read_text(current_editor) != "":
                raise ComputerUseError("computer_use_notepad_not_blank")
            if not self.control_active or not authorization_is_active(context):
                raise ComputerUseError("computer_use_stopped_before_input")
            try:
                self._write_text(current_editor, text)
            except Exception as exc:
                raise ComputerUseError("computer_use_outcome_unknown") from exc
            deadline = time.monotonic() + 5
            observed = ""
            while time.monotonic() < deadline:
                observed = self._read_text(current_editor)
                if observed == text or self.emergency_stop.is_stopped:
                    break
                time.sleep(0.05)
            if observed != text:
                raise ComputerUseError("computer_use_outcome_unknown")
            return {
                "provider": "windows_uia",
                "application": "Notepad",
                "target_id": target.target_id,
                "document_id": target.document_id,
                "window_title": target.window_title,
                "character_count": len(observed),
                "content_sha256": hashlib.sha256(observed.encode("utf-8")).hexdigest(),
                "verified": observed == text,
                "saved": False,
                "emergency_stopped": self.emergency_stop.is_stopped,
                "simulated": False,
            }
        except ComputerUseError:
            raise
        except Exception as exc:
            raise ComputerUseError("computer_use_action_failed") from exc
        finally:
            self._action_lock.release()


def build_windows_computer_tools(
    adapter: WindowsNotepadAdapter,
    authorization_is_active: Callable[[ToolContext], bool],
) -> dict[str, ToolSpec]:
    def require_session(context: ToolContext) -> None:
        if adapter.emergency_stop.is_stopped:
            raise ComputerUseError("computer_use_emergency_stopped")
        if not authorization_is_active(context):
            raise ComputerUseError("computer_use_session_expired_or_cancelled")

    def launch(_values: ToolInput, context: ToolContext) -> dict:
        require_session(context)
        return adapter.open_notepad(context, authorization_is_active)

    def observe(values: ToolInput, context: ToolContext) -> dict:
        require_session(context)
        if not isinstance(values, ObserveNotepadInput):
            raise ComputerUseError("invalid_tool_parameters")
        return adapter.observe_notepad(values.target_id, values.document_id, context)

    def prepare(values: ToolInput, context: ToolContext) -> dict:
        require_session(context)
        if not isinstance(values, PrepareNotepadTextInput):
            raise ComputerUseError("invalid_tool_parameters")
        return adapter.prepare_text(
            target_id=values.target_id,
            document_id=values.document_id,
            window_title=values.window_title,
            text=values.text,
            context=context,
            authorization_is_active=authorization_is_active,
        )

    return {
        "computer_open_notepad": ToolSpec(
            name="computer_open_notepad",
            description=(
                "Open and bind a new Notepad window, unless the user explicitly selected a "
                "specific blank Notepad document through the local device UI. Never select a "
                "window or document without that launch or explicit user selection."
            ),
            input_model=OpenNotepadInput,
            required_permissions=frozenset({"computer:launch"}),
            risk="low",
            requires_approval=False,
            handler=launch,
            verifier=lambda _values, result, _context: (
                result.get("provider") == "windows_uia"
                and result.get("application") == "Notepad"
                and bool(result.get("target_id"))
                and bool(result.get("document_id"))
                and (
                    result.get("launched_by_aster") is True
                    or result.get("manually_selected") is True
                )
                and result.get("document_blank") is True
            ),
            timeout_seconds=20,
            max_attempts=1,
            simulated=False,
        ),
        "computer_observe_notepad": ToolSpec(
            name="computer_observe_notepad",
            description=(
                "Inspect accessibility controls in the exact Notepad window and document opened "
                "by Aster. Return only the bound title, control types, and blank state, not text."
            ),
            input_model=ObserveNotepadInput,
            required_permissions=frozenset({"computer:observe"}),
            risk="read",
            requires_approval=False,
            handler=observe,
            verifier=lambda values, result, _context: (
                isinstance(values, ObserveNotepadInput)
                and result.get("provider") == "windows_uia"
                and result.get("application") == "Notepad"
                and result.get("target_id") == values.target_id
                and result.get("document_blank") in {True, False}
            ),
            timeout_seconds=12,
            max_attempts=1,
            simulated=False,
        ),
        "computer_prepare_notepad_text": ToolSpec(
            name="computer_prepare_notepad_text",
            description=(
                "Enter exact approved text into the exact bound blank Notepad document, read it "
                "back, and leave it unsaved. Never switch to another window or document."
            ),
            input_model=PrepareNotepadTextInput,
            required_permissions=frozenset({"computer:type"}),
            risk="sensitive",
            requires_approval=True,
            handler=prepare,
            verifier=lambda values, result, _context: (
                isinstance(values, PrepareNotepadTextInput)
                and result.get("provider") == "windows_uia"
                and result.get("target_id") == values.target_id
                and result.get("document_id") == values.document_id
                and result.get("verified") is True
                and result.get("saved") is False
                and result.get("content_sha256")
                == hashlib.sha256(values.text.encode("utf-8")).hexdigest()
            ),
            timeout_seconds=20,
            max_attempts=1,
            simulated=False,
        ),
    }
