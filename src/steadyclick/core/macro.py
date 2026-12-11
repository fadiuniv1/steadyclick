"""Macro sequencing: ordered steps (click / key / delay / move) with loops.

Same safety discipline as the clicker: explicit start only, one worker
thread, generation checks, stop/panic wake a sleeping worker immediately,
hard caps on loops/delays/coords/duration, inputs released on every exit.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from enum import StrEnum

from steadyclick.core.hotkeys import normalize_hotkey
from steadyclick.core.safety import HARD_MAX_DURATION_MS
from steadyclick.core.state import MouseButton, StopReason

HARD_MAX_LOOPS = 1000
HARD_MAX_DELAY_MS = 60_000
HARD_MAX_COORD = 100_000


def _clamp_int(value: object, lo: int, hi: int, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return max(lo, min(hi, int(value)))


class MacroState(StrEnum):
    STOPPED = "stopped"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class ClickStep:
    button: MouseButton = MouseButton.LEFT
    x: int | None = None
    y: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "button", MouseButton.from_value(self.button))
        if (self.x is None) != (self.y is None):
            raise ValueError("A fixed-position click needs both x and y.")
        if self.x is not None:
            object.__setattr__(self, "x", _clamp_int(self.x, 0, HARD_MAX_COORD, 0))
            object.__setattr__(self, "y", _clamp_int(self.y, 0, HARD_MAX_COORD, 0))

    @property
    def is_fixed(self) -> bool:
        return self.x is not None

    def describe(self) -> str:
        if self.is_fixed:
            return f"Click {self.button.value} at ({self.x}, {self.y})"
        return f"Click {self.button.value}"


@dataclass(frozen=True, slots=True)
class KeyStep:
    spec: str = "A"

    def __post_init__(self) -> None:
        object.__setattr__(self, "spec", normalize_hotkey(str(self.spec)))

    def describe(self) -> str:
        return f"Press {self.spec}"


@dataclass(frozen=True, slots=True)
class DelayStep:
    ms: int = 100

    def __post_init__(self) -> None:
        object.__setattr__(self, "ms", _clamp_int(self.ms, 0, HARD_MAX_DELAY_MS, 100))

    def describe(self) -> str:
        return f"Wait {self.ms} ms"


@dataclass(frozen=True, slots=True)
class MoveStep:
    x: int = 0
    y: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "x", _clamp_int(self.x, 0, HARD_MAX_COORD, 0))
        object.__setattr__(self, "y", _clamp_int(self.y, 0, HARD_MAX_COORD, 0))

    def describe(self) -> str:
        return f"Move mouse to ({self.x}, {self.y})"


MacroStep = ClickStep | KeyStep | DelayStep | MoveStep


def step_to_dict(step) -> dict:
    if isinstance(step, ClickStep):
        data = {"type": "click", "button": step.button.value}
        if step.is_fixed:
            data["x"] = step.x
            data["y"] = step.y
        return data
    if isinstance(step, KeyStep):
        return {"type": "key", "spec": step.spec}
    if isinstance(step, DelayStep):
        return {"type": "delay", "ms": step.ms}
    if isinstance(step, MoveStep):
        return {"type": "move", "x": step.x, "y": step.y}
    raise TypeError(f"Cannot serialize step: {step!r}")


def step_from_dict(data) -> MacroStep:
    if not isinstance(data, dict):
        raise ValueError(f"Macro step must be an object, got {type(data).__name__}.")
    kind = data.get("type")
    if kind == "click":
        return ClickStep(
            MouseButton.from_value(data.get("button")),
            x=data.get("x"),
            y=data.get("y"),
        )
    if kind == "key":
        spec = data.get("spec")
        if not isinstance(spec, str) or not spec.strip():
            raise ValueError("Key step needs a non-empty 'spec'.")
        return KeyStep(spec)  # ValueError propagates for invalid specs
    if kind == "delay":
        return DelayStep(data.get("ms", 100))
    if kind == "move":
        return MoveStep(data.get("x", 0), data.get("y", 0))
    raise ValueError(f"Unknown macro step type: {kind!r}")


@dataclass(frozen=True, slots=True)
class Macro:
    name: str = "Macro"
    steps: tuple = ()
    loops: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "steps", tuple(self.steps))
        object.__setattr__(self, "loops", _clamp_int(self.loops, 1, HARD_MAX_LOOPS, 1))

    def to_dict(self) -> dict:
        return {
            "name": str(self.name),
            "loops": self.loops,
            "steps": [step_to_dict(step) for step in self.steps],
        }

    @classmethod
    def from_dict(cls, data) -> Macro:
        if not isinstance(data, dict):
            raise ValueError(f"Macro must be an object, got {type(data).__name__}.")
        steps_data = data.get("steps", [])
        if not isinstance(steps_data, (list, tuple)):
            raise ValueError("Macro 'steps' must be a list.")
        return cls(
            name=str(data.get("name") or "Macro"),
            steps=tuple(step_from_dict(item) for item in steps_data),
            loops=data.get("loops", 1),
        )


@dataclass(frozen=True, slots=True)
class MacroSnapshot:
    state: MacroState
    step_index: int
    loops_done: int
    steps_done: int
    elapsed_ms: int
    last_stop_reason: StopReason
    last_error: str | None

    @property
    def is_running(self) -> bool:
        return self.state is MacroState.RUNNING


class MacroRunner:
    def __init__(
        self,
        mouse,
        keyboard,
        on_snapshot: Callable[[MacroSnapshot], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._mouse = mouse
        self._keyboard = keyboard
        self._on_snapshot = on_snapshot
        self._clock = clock

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._stop_event.set()
        self._thread: threading.Thread | None = None
        self._generation = 0
        self._shutdown = False

        self._state = MacroState.STOPPED
        self._step_index = 0
        self._loops_done = 0
        self._steps_done = 0
        self._started_at: float | None = None
        self._elapsed_frozen_ms = 0
        self._last_stop_reason = StopReason.NONE
        self._last_error: str | None = None
        self._last_button = MouseButton.LEFT

    def snapshot(self) -> MacroSnapshot:
        with self._lock:
            elapsed = self._elapsed_frozen_ms
            if self._started_at is not None and self._state is MacroState.RUNNING:
                elapsed = int((self._clock() - self._started_at) * 1000)
            return MacroSnapshot(
                state=self._state,
                step_index=self._step_index,
                loops_done=self._loops_done,
                steps_done=self._steps_done,
                elapsed_ms=max(0, elapsed),
                last_stop_reason=self._last_stop_reason,
                last_error=self._last_error,
            )

    def mouse_position(self) -> tuple[int, int]:
        """Current mouse position (for the panel's From-cursor helper)."""
        return self._mouse.position()

    def _notify(self) -> None:
        if self._on_snapshot is not None:
            with suppress(Exception):
                self._on_snapshot(self.snapshot())

    def start(self, macro: Macro) -> bool:
        if not macro.steps:
            return False
        with self._lock:
            if self._shutdown or self._state is MacroState.RUNNING:
                return False
            self._generation += 1
            generation = self._generation
            self._state = MacroState.RUNNING
            self._step_index = 0
            self._loops_done = 0
            self._steps_done = 0
            self._started_at = self._clock()
            self._elapsed_frozen_ms = 0
            self._last_error = None
            self._stop_event = threading.Event()
            stop_event = self._stop_event
            self._thread = threading.Thread(
                target=self._run,
                args=(generation, macro, stop_event),
                name="steadyclick-macro",
                daemon=True,
            )
            thread = self._thread
        thread.start()
        self._notify()
        return True

    def stop(self) -> None:
        self._halt(StopReason.USER)

    def panic_stop(self) -> None:
        self._halt(StopReason.PANIC)

    def _halt(self, reason: StopReason) -> None:
        with self._lock:
            thread = self._thread
            event = self._stop_event
            if self._state is MacroState.RUNNING:
                self._state = MacroState.STOPPING
            if self._state is not MacroState.ERROR:
                self._last_stop_reason = reason
            if self._started_at is not None:
                self._elapsed_frozen_ms = int((self._clock() - self._started_at) * 1000)
        event.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        self._release_all()
        with self._lock:
            if self._state is MacroState.STOPPING:
                self._state = MacroState.STOPPED
            self._thread = None
        self._notify()

    def shutdown(self) -> None:
        with self._lock:
            if self._shutdown:
                return
            self._shutdown = True
        self._halt(StopReason.SHUTDOWN)

    def _release_all(self) -> None:
        with suppress(Exception):
            self._keyboard.release_all()
        with suppress(Exception):
            self._mouse.release(self._last_button)

    def _execute(self, step, stop_event: threading.Event) -> bool:
        """Execute one step. Returns False if a stop was requested mid-step."""
        if isinstance(step, ClickStep):
            self._last_button = step.button
            if step.is_fixed:
                self._mouse.move(step.x, step.y)
            self._mouse.click(step.button)
        elif isinstance(step, KeyStep):
            self._keyboard.tap(step.spec)
        elif isinstance(step, MoveStep):
            self._mouse.move(step.x, step.y)
        elif isinstance(step, DelayStep):
            return not stop_event.wait(step.ms / 1000.0)
        else:
            raise TypeError(f"Unknown macro step: {step!r}")
        return True

    def _run(self, generation: int, macro: Macro, stop_event: threading.Event) -> None:
        def stale() -> bool:
            with self._lock:
                return generation != self._generation or self._shutdown

        error: str | None = None
        reason = StopReason.USER
        completed_loops = 0
        try:
            for loop in range(macro.loops):
                halted = False
                for index, step in enumerate(macro.steps):
                    if stop_event.is_set() or stale():
                        halted = True
                        break
                    with self._lock:
                        self._step_index = index
                        self._loops_done = loop
                        started_at = self._started_at or self._clock()
                    elapsed_ms = (self._clock() - started_at) * 1000
                    if elapsed_ms >= HARD_MAX_DURATION_MS:
                        reason = StopReason.LIMIT_DURATION
                        halted = True
                        break
                    if not self._execute(step, stop_event):
                        halted = True
                        break
                    with self._lock:
                        self._steps_done += 1
                        self._elapsed_frozen_ms = int((self._clock() - started_at) * 1000)
                    self._notify()
                if halted:
                    break
                completed_loops = loop + 1
        except Exception as exc:
            error = str(exc) or exc.__class__.__name__
        finally:
            with self._lock:
                if self._started_at is not None:
                    self._elapsed_frozen_ms = int((self._clock() - self._started_at) * 1000)
                self._loops_done = completed_loops
                if error is not None:
                    self._state = MacroState.ERROR
                    self._last_error = error
                    self._last_stop_reason = StopReason.ERROR
                elif self._state in (MacroState.RUNNING, MacroState.STOPPING):
                    self._state = MacroState.STOPPED
                    if reason is not StopReason.USER:
                        self._last_stop_reason = reason
            self._release_all()
            self._notify()
