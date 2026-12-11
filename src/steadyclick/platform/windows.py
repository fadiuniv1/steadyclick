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


def make_foreground_checker(hwnd: int):
    """Return a callable that is True while `hwnd` stays in the foreground."""

    def check() -> bool:
        return is_foreground(hwnd)

    return check
