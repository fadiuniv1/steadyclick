"""Test doubles. Kept out of production code."""

from __future__ import annotations

import threading
import time

from steadyclick.core.state import MouseButton


class FakeMouse:
    def __init__(self, fail_after: int | None = None) -> None:
        self._lock = threading.Lock()
        self.clicks: list[MouseButton] = []
        self.released: list[MouseButton] = []
        self.click_times: list[float] = []
        self.fail_after = fail_after
        self._calls = 0

    def click(self, button: MouseButton) -> None:
        with self._lock:
            self._calls += 1
            if self.fail_after is not None and self._calls > self.fail_after:
                raise RuntimeError("synthetic mouse failure")
            self.clicks.append(button)
            self.click_times.append(time.monotonic())

    def release(self, button: MouseButton) -> None:
        with self._lock:
            self.released.append(button)

    @property
    def count(self) -> int:
        with self._lock:
            return len(self.clicks)


def wait_until(predicate, timeout: float = 3.0, step: float = 0.005) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return predicate()
