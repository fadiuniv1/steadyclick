"""Mouse adapters. Production uses pynput; tests inject a fake.

Coordinate contract: `move`/`position` use *logical* (Qt) coordinates,
the same space as regions from the screen capture and region picker.
Adapters convert to physical device pixels for the OS, because in a
DPI-aware process Windows/pynput expect physical pixels — passing
logical values through lands clicks scaled toward the origin
(error = logical x (1/dpr - 1) per axis, e.g. -90/-74px at 125%).
"""

from __future__ import annotations

import contextlib
import ctypes
import ctypes.wintypes
import sys
import threading
from typing import Protocol

from steadyclick.core.state import MouseButton


def logical_to_physical(x: int, y: int, scale: float) -> tuple[int, int]:
    return int(round(x * scale)), int(round(y * scale))


def physical_to_logical(x: int, y: int, scale: float) -> tuple[int, int]:
    if not scale:
        scale = 1.0
    return int(round(x / scale)), int(round(y / scale))


def _screen_scale_at(x: float, y: float, fallback: float = 1.0) -> float:
    """DevicePixelRatio of the screen containing a logical point (Qt if present)."""
    try:
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        if app is None:
            return fallback
        screen = QGuiApplication.screenAt(QPoint(int(round(x)), int(round(y)))) or (
            QGuiApplication.primaryScreen()
        )
        if screen is None:
            return fallback
        return float(screen.devicePixelRatio() or fallback)
    except Exception:
        return fallback


class Mouse(Protocol):
    def click(self, button: MouseButton) -> None: ...
    def release(self, button: MouseButton) -> None: ...
    def move(self, x: int, y: int) -> None: ...
    def position(self) -> tuple[int, int]: ...


class PynputMouse:
    def __init__(self, scale: float = 1.0, controller=None) -> None:
        self._lock = threading.Lock()
        self._scale = float(scale) if scale else 1.0
        from pynput.mouse import Button, Controller

        self._controller = controller if controller is not None else Controller()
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
            scale = _screen_scale_at(x, y, self._scale)
            self._controller.position = logical_to_physical(int(x), int(y), scale)

    def position(self) -> tuple[int, int]:
        with self._lock:
            x, y = self._controller.position
            scale = _screen_scale_at(x / self._scale, y / self._scale, self._scale)
            return physical_to_logical(int(x), int(y), scale)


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

    def __init__(self, scale: float = 1.0) -> None:
        if sys.platform != "win32":
            raise RuntimeError("WindowsMouse is only available on Windows.")
        self._user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        self._scale = float(scale) if scale else 1.0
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
            scale = _screen_scale_at(x, y, self._scale)
            px, py = logical_to_physical(int(x), int(y), scale)
            self._user32.SetCursorPos(px, py)

    def position(self) -> tuple[int, int]:
        point = ctypes.wintypes.POINT()
        self._user32.GetCursorPos(ctypes.byref(point))
        scale = _screen_scale_at(point.x / self._scale, point.y / self._scale, self._scale)
        return physical_to_logical(int(point.x), int(point.y), scale)


def create_mouse(scale: float = 1.0) -> Mouse:
    try:
        return PynputMouse(scale=scale)
    except Exception:
        return WindowsMouse(scale=scale)
