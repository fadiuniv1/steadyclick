"""Shared state types for the clicker core. UI-framework free."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class MouseButton(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"

    @classmethod
    def from_value(cls, value: object) -> MouseButton:
        if isinstance(value, cls):
            return value
        text = str(value or "").strip().lower()
        for member in cls:
            if member.value == text:
                return member
        return cls.LEFT


class ClickerState(StrEnum):
    STOPPED = "stopped"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"


class StopReason(StrEnum):
    NONE = "none"
    USER = "user"
    PANIC = "panic"
    LIMIT_CLICKS = "limit_clicks"
    LIMIT_DURATION = "limit_duration"
    TARGET_LOST = "target_lost"
    PIXEL_NOT_FOUND = "pixel_not_found"
    TEMPLATE_NOT_FOUND = "template_not_found"
    ERROR = "error"
    SHUTDOWN = "shutdown"


class ClickMode(StrEnum):
    TOGGLE = "toggle"
    BURST = "burst"
    TIMED = "timed"
    HOLD = "hold"


class ClickPattern(StrEnum):
    STEADY = "steady"
    RAMP_UP = "ramp_up"
    RAMP_DOWN = "ramp_down"
    PULSE = "pulse"


STOP_REASON_LABELS = {
    StopReason.NONE: "Not run yet",
    StopReason.USER: "Stopped by you",
    StopReason.PANIC: "Emergency stop",
    StopReason.LIMIT_CLICKS: "Click limit reached",
    StopReason.LIMIT_DURATION: "Time limit reached",
    StopReason.TARGET_LOST: "Target window lost focus",
    StopReason.PIXEL_NOT_FOUND: "Color not found",
    StopReason.TEMPLATE_NOT_FOUND: "Image not found",
    StopReason.ERROR: "Stopped after an error",
    StopReason.SHUTDOWN: "App shutting down",
}


@dataclass(frozen=True, slots=True)
class ClickerSnapshot:
    state: ClickerState
    interval_ms: int
    button: MouseButton
    clicks_this_run: int
    elapsed_ms: int
    last_stop_reason: StopReason
    last_error: str | None
    mode: str = "toggle"
    pattern: str = "steady"

    @property
    def is_running(self) -> bool:
        return self.state is ClickerState.RUNNING
