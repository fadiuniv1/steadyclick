"""Windows foreground-window helpers (ctypes, stdlib only)."""

from __future__ import annotations

import ctypes
import sys


def _user32():
    if sys.platform != "win32":
        return None
    return ctypes.windll.user32  # type: ignore[attr-defined]


def foreground_window() -> int:
    user32 = _user32()
    if user32 is None:
        return 0
    try:
        return int(user32.GetForegroundWindow())
    except Exception:
        return 0


def window_title(hwnd: int) -> str:
    user32 = _user32()
    if user32 is None or not hwnd:
        return ""
    try:
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value
    except Exception:
        return ""


def is_foreground(hwnd: int) -> bool:
    if not hwnd:
        return False
    return foreground_window() == hwnd


def foreground_process_name() -> str:
    """Lowercase exe basename of the foreground window's process ('' if unknown)."""
    user32 = _user32()
    if user32 is None:
        return ""
    try:
        hwnd = int(user32.GetForegroundWindow())
        if not hwnd:
            return ""
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            size = ctypes.c_uint32(32768)
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return ""
            path = buffer.value.replace("\\", "/")
            return path.rsplit("/", 1)[-1].lower()
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return ""


def make_foreground_checker(hwnd: int):
    """Return a callable that is True while `hwnd` stays in the foreground."""

    def check() -> bool:
        return is_foreground(hwnd)

    return check
