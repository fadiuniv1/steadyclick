"""Recording Phase A core: raw input events -> macro steps (pure, no I/O).

Privacy by construction: printable character key events are dropped and
counted, never converted to steps. Mouse moves/wheel events are dropped
(drags keep only their endpoints). Callers (the future listener layer)
supply logical coordinates; conversion itself touches no OS APIs.
"""

from __future__ import annotations

from dataclasses import dataclass

from steadyclick.core.macro import (
    HARD_MAX_DELAY_MS,
    ClickStep,
    DelayStep,
    KeyStep,
    MacroStep,
    MoveStep,
)
from steadyclick.core.state import MouseButton

DEFAULT_MAX_STEPS = 10_000
_MIN_DELAY_MS = 50
_QUANTIZE_MS = 10
_CLICK_MAX_MOVE_PX = 5
_CLICK_MAX_DURATION_MS = 500


@dataclass(frozen=True, slots=True)
class MouseEvent:
    kind: str  # "press" | "release" | "move" | "wheel"
    x: int
    y: int
    button: MouseButton | None = None
    t_ms: int = 0


@dataclass(frozen=True, slots=True)
class KeyEvent:
    kind: str  # "press" | "release"
    spec: str
    t_ms: int = 0
    printable: bool = False


@dataclass(frozen=True, slots=True)
class RecordingResult:
    steps: tuple[MacroStep, ...]
    skipped_char_events: int = 0
    dropped_events: int = 0


def _quantized_delay(gap_ms: int) -> int:
    quantized = int(round(gap_ms / _QUANTIZE_MS)) * _QUANTIZE_MS
    return max(0, min(HARD_MAX_DELAY_MS, quantized))


def convert_events(
    events,
    *,
    min_delay_ms: int = _MIN_DELAY_MS,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> RecordingResult:
    """Convert a chronological raw event stream into macro steps."""
    steps: list[MacroStep] = []
    skipped_chars = 0
    dropped = 0
    last_t: int | None = None
    pending: MouseEvent | None = None

    def emit_delay_before(t_ms: int) -> None:
        nonlocal last_t
        if last_t is None or len(steps) >= max_steps:
            return
        gap = t_ms - last_t
        if gap >= min_delay_ms:
            delay = _quantized_delay(gap)
            if delay > 0:
                steps.append(DelayStep(delay))

    for event in events:
        if len(steps) >= max_steps:
            break
        if isinstance(event, MouseEvent):
            if event.kind == "press":
                if pending is not None:
                    dropped += 1  # previous press never released
                pending = event
            elif event.kind == "release":
                if pending is None or event.button != pending.button:
                    dropped += 1
                    continue
                press_event = pending
                pending = None
                button = press_event.button or MouseButton.LEFT
                dx = event.x - press_event.x
                dy = event.y - press_event.y
                is_click = (
                    dx * dx + dy * dy <= _CLICK_MAX_MOVE_PX * _CLICK_MAX_MOVE_PX
                    and event.t_ms - press_event.t_ms <= _CLICK_MAX_DURATION_MS
                )
                if is_click:
                    emit_delay_before(press_event.t_ms)
                    if len(steps) < max_steps:
                        steps.append(ClickStep(button, x=press_event.x, y=press_event.y))
                    last_t = event.t_ms
                else:
                    emit_delay_before(press_event.t_ms)
                    if len(steps) < max_steps:
                        steps.append(MoveStep(press_event.x, press_event.y))
                    last_t = press_event.t_ms
                    hold_gap = event.t_ms - press_event.t_ms
                    if hold_gap >= min_delay_ms and len(steps) < max_steps:
                        steps.append(DelayStep(_quantized_delay(hold_gap)))
                    if len(steps) < max_steps:
                        steps.append(ClickStep(button, x=event.x, y=event.y))
                    last_t = event.t_ms
            else:  # move / wheel / unknown kinds: never replayed verbatim
                dropped += 1
        elif isinstance(event, KeyEvent):
            if event.kind != "press":
                continue  # releases are implicit in tap semantics
            if event.printable:
                skipped_chars += 1
                continue
            try:
                key_step = KeyStep(event.spec)
            except ValueError:
                dropped += 1
                continue
            emit_delay_before(event.t_ms)
            if len(steps) < max_steps:
                steps.append(key_step)
                last_t = event.t_ms
        else:
            dropped += 1

    return RecordingResult(
        steps=tuple(steps),
        skipped_char_events=skipped_chars,
        dropped_events=dropped,
    )
