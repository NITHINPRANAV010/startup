import ctypes
import importlib.util
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from aster_backend.windows_executor import WindowsUiAutomationExecutor


def test_executor_serializes_operations_on_one_thread_and_returns_results():
    executor = WindowsUiAutomationExecutor(thread_name="test-aster-windows-uia")
    calls = []
    active = 0
    maximum_active = 0
    guard = threading.Lock()

    def operation(value):
        nonlocal active, maximum_active
        with guard:
            active += 1
            maximum_active = max(maximum_active, active)
        time.sleep(0.005)
        with guard:
            active -= 1
            calls.append((value, threading.get_ident()))
        return value * 2

    try:
        with ThreadPoolExecutor(max_workers=4) as callers:
            results = list(
                callers.map(lambda value: executor.execute(lambda: operation(value)), range(8))
            )

        assert sorted(results) == [value * 2 for value in range(8)]
        assert len({thread_id for _, thread_id in calls}) == 1
        assert next(iter({thread_id for _, thread_id in calls})) == executor.thread_id
        assert maximum_active == 1
    finally:
        executor.close()


def test_executor_preserves_operation_exceptions_and_closes():
    executor = WindowsUiAutomationExecutor(thread_name="test-aster-windows-uia-error")

    def fail():
        raise ValueError("safe test failure")

    try:
        with pytest.raises(ValueError, match="safe test failure"):
            executor.execute(fail)
    finally:
        executor.close()

    with pytest.raises(RuntimeError, match="closed"):
        executor.execute(lambda: None)


@pytest.mark.skipif(os.name != "nt", reason="Windows COM is required")
@pytest.mark.skipif(
    importlib.util.find_spec("pywinauto") is None,
    reason="The optional Windows UI Automation dependency is not installed",
)
def test_executor_thread_uses_com_multithreaded_apartment():
    executor = WindowsUiAutomationExecutor(thread_name="test-aster-windows-uia-mta")

    def apartment_type():
        import pywinauto  # noqa: F401

        ole32 = ctypes.OleDLL("ole32")
        apartment = ctypes.c_int()
        qualifier = ctypes.c_int()
        ole32.CoGetApartmentType.argtypes = [
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
        ]
        ole32.CoGetApartmentType.restype = ctypes.c_long
        result = int(ole32.CoGetApartmentType(ctypes.byref(apartment), ctypes.byref(qualifier)))
        assert result >= 0
        return apartment.value

    try:
        # APTTYPE_MTA is 1 in the Windows COM API.
        assert executor.execute(apartment_type) == 1
    finally:
        executor.close()
