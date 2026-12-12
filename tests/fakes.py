"""Test doubles. Kept out of production code."""

from __future__ import annotations

import threading
import time

from steadyclick.core.state import MouseButton


class FakeKeyboard:
    def __init__(self, fail: bool = False) -> None:
        self.taps: list[str] = []
        self.events: list[tuple[str, str]] = []
        self.released_all = 0
        self.fail = fail

    def tap(self, spec: str) -> None:
        if self.fail:
            raise RuntimeError("synthetic keyboard failure")
        self.taps.append(spec)

    def press(self, spec: str) -> None:
        if self.fail:
            raise RuntimeError("synthetic keyboard failure")
        self.events.append(("press", spec))

    def release(self, spec: str) -> None:
        self.events.append(("release", spec))

    def release_all(self) -> None:
        self.released_all += 1


class FakeMouse:
    def __init__(self, fail_after: int | None = None) -> None:
        self._lock = threading.Lock()
        self.clicks: list[MouseButton] = []
        self.released: list[MouseButton] = []
        self.click_times: list[float] = []
        self.moves: list[tuple[int, int]] = []
        self.events: list[tuple] = []
        self.pos: tuple[int, int] = (0, 0)
        self.fail_after = fail_after
        self._calls = 0

    def move(self, x: int, y: int) -> None:
        with self._lock:
            self.moves.append((x, y))
            self.events.append(("move", x, y))
            self.pos = (x, y)

    def position(self) -> tuple[int, int]:
        with self._lock:
            return self.pos

    def click(self, button: MouseButton) -> None:
        with self._lock:
            self._calls += 1
            if self.fail_after is not None and self._calls > self.fail_after:
                raise RuntimeError("synthetic mouse failure")
            self.clicks.append(button)
            self.click_times.append(time.monotonic())
            self.events.append(("click", button))

    def release(self, button: MouseButton) -> None:
        with self._lock:
            self.released.append(button)

    @property
    def count(self) -> int:
        with self._lock:
            return len(self.clicks)


class FakeScreen:
    """Returns a configured frame; records every requested region."""

    def __init__(self, frame=None, fail: bool = False, on_capture=None):
        from steadyclick.core.pixels import ScreenFrame

        self.frame = frame if frame is not None else ScreenFrame(0, 0, ())
        self.fail = fail
        self.on_capture = on_capture  # optional hook invoked mid-capture
        self.regions: list[tuple] = []

    def capture(self, region):
        self.regions.append(tuple(region))
        if self.on_capture is not None:
            self.on_capture()
        if self.fail:
            raise RuntimeError("synthetic capture failure")
        return self.frame


def wait_until(predicate, timeout: float = 3.0, step: float = 0.005) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return predicate()
