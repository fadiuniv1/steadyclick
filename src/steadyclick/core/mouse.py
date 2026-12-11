"""Mouse adapters. Production uses pynput; tests inject a fake."""

from __future__ import annotations

import contextlib
import ctypes
import ctypes.wintypes
import sys
import threading
from typing import Protocol

from steadyclick.core.state import MouseButton


class Mouse(Protocol):
    def click(self, button: MouseButton) -> None: ...
    def release(self, button: MouseButton) -> None: ...
    def move(self, x: int, y: int) -> None: ...
    def position(self) -> tuple[int, int]: ...


class PynputMouse:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        from pynput.mouse import Button, Controller

        self._controller = Controller()
        self._buttons = {
            MouseButton.LEFT: Button.left,
            MouseButton.RIGHT: Button.right,
            MouseButton.MIDDLE: Button.middle,
        }

    def click(self, button: MouseButton) -> None:
        with self._lock:
            self._controller.click(self._buttons[button])

    def release(self, button: MouseButton) -> None:
        with self._lock, contextlib.suppress(Exception):
            self._controller.release(self._buttons[button])

    def move(self, x: int, y: int) -> None:
        with self._lock:
            self._controller.position = (int(x), int(y))

    def position(self) -> tuple[int, int]:
        with self._lock:
            x, y = self._controller.position
            return int(x), int(y)


_FLAGS = {
    (MouseButton.LEFT, True): 0x0002,  # LEFTDOWN
    (MouseButton.LEFT, False): 0x0004,  # LEFTUP
    (MouseButton.RIGHT, True): 0x0008,
    (MouseButton.RIGHT, False): 0x0010,
    (MouseButton.MIDDLE, True): 0x0020,
    (MouseButton.MIDDLE, False): 0x0040,
}


class WindowsMouse:
    """Stdlib fallback (ctypes mouse_event) when pynput is unavailable."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("WindowsMouse is only available on Windows.")
        self._user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        self._lock = threading.Lock()

    def _send(self, button: MouseButton, down: bool) -> None:
        self._user32.mouse_event(_FLAGS[(button, down)], 0, 0, 0, 0)

    def click(self, button: MouseButton) -> None:
        with self._lock:
            self._send(button, True)
            self._send(button, False)

    def release(self, button: MouseButton) -> None:
        with self._lock, contextlib.suppress(Exception):
            self._send(button, False)

    def move(self, x: int, y: int) -> None:
        with self._lock:
            self._user32.SetCursorPos(int(x), int(y))

    def position(self) -> tuple[int, int]:
        point = ctypes.wintypes.POINT()
        self._user32.GetCursorPos(ctypes.byref(point))
        return int(point.x), int(point.y)


def create_mouse() -> Mouse:
    try:
        return PynputMouse()
    except Exception:
        return WindowsMouse()
