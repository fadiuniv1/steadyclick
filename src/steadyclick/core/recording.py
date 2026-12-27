"""Recording Phase A core: raw input events -> macro steps (pure, no I/O).

Privacy by construction: printable character key events are dropped and
counted, never converted to steps. Mouse moves/wheel events are dropped
(drags keep only their endpoints). Callers (the future listener layer)
supply logical coordinates; conversion itself touches no OS APIs.
"""

from __future__ import annotations

import contextlib
import threading
import time as _time
from dataclasses import dataclass

from steadyclick.core.macro import (
    HARD_MAX_DELAY_MS,
    ClickStep,
    DelayStep,
    KeyStep,
    MacroStep,
    MoveStep,
)
from steadyclick.core.mouse import _screen_scale_at, physical_to_logical
from steadyclick.core.state import MouseButton

DEFAULT_MAX_STEPS = 10_000
_MIN_DELAY_MS = 50
_QUANTIZE_MS = 10
_CLICK_MAX_MOVE_PX = 5
_CLICK_MAX_DURATION_MS = 500
DEFAULT_MAX_DURATION_S = 60.0
MAX_DURATION_S = 300.0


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
    skipped_excluded: int = 0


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


_MODIFIER_DISPLAY = {"<ctrl>": "Ctrl", "<shift>": "Shift", "<alt>": "Alt", "<cmd>": "Meta"}
_MODIFIER_ORDER = ("<ctrl>", "<shift>", "<alt>", "<cmd>")
_SPECIAL_NAMES = {
    "space": "Space",
    "enter": "Enter",
    "esc": "Esc",
    "tab": "Tab",
    "backspace": "Backspace",
    "delete": "Delete",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "page_up": "PageUp",
    "page_down": "PageDown",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "caps_lock": "CapsLock",
    "num_lock": "NumLock",
    "scroll_lock": "ScrollLock",
    "print_screen": "PrintScreen",
    "pause": "Pause",
}


def _default_listener_factory(mouse_cb, key_cb):
    from pynput import keyboard, mouse

    return [
        mouse.Listener(
            on_click=mouse_cb["click"], on_move=mouse_cb["move"], on_scroll=mouse_cb["scroll"]
        ),
        keyboard.Listener(on_press=key_cb["press"], on_release=key_cb["release"]),
    ]


class Recorder:
    """Captures input events into memory only; converts on stop().

    Printable character keystrokes are tagged printable and dropped by
    convert_events, so typed text (including passwords) is never stored
    in a profile. Excluded foreground apps pause capture entirely.
    """

    def __init__(
        self,
        listener_factory=None,
        clock=_time.monotonic,
        excluded_apps=(),
        foreground_app=None,
        max_duration_s: float = DEFAULT_MAX_DURATION_S,
        max_events: int = DEFAULT_MAX_STEPS,
        timer_factory=None,
    ) -> None:
        self._factory = listener_factory or _default_listener_factory
        self._clock = clock
        self._foreground_app = foreground_app
        self._max_duration_s = min(float(max_duration_s), MAX_DURATION_S)
        self._max_events = int(max_events)
        self._timer_factory = timer_factory or threading.Timer
        self._duration_timer: threading.Timer | None = None
        self._excluded_apps = {str(a).strip().lower() for a in excluded_apps if str(a).strip()}
        self._events: list = []
        self._listeners: list = []
        self._recording = False
        self._started_at: float | None = None
        self._last_elapsed_s = 0.0
        self._pressed_modifiers: set[str] = set()
        self.skipped_excluded = 0

    @property
    def excluded_apps(self) -> set[str]:
        return set(self._excluded_apps)

    @excluded_apps.setter
    def excluded_apps(self, values) -> None:
        self._excluded_apps = {str(a).strip().lower() for a in values if str(a).strip()}

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def event_count(self) -> int:
        return len(self._events)

    def elapsed_s(self) -> float:
        if self._recording and self._started_at is not None:
            return max(0.0, self._clock() - self._started_at)
        return self._last_elapsed_s

    def start(self) -> bool:
        if self._recording:
            return False
        self._events.clear()
        self.skipped_excluded = 0
        self._pressed_modifiers.clear()
        mouse_cb = {
            "click": self._on_mouse_click,
            "move": self._on_mouse_move,
            "scroll": self._on_mouse_scroll,
        }
        key_cb = {"press": self._on_key_press, "release": self._on_key_release}
        self._listeners = list(self._factory(mouse_cb, key_cb))
        self._started_at = self._clock()
        self._recording = True
        for listener in self._listeners:
            listener.start()
        if self._max_duration_s > 0:
            self._duration_timer = self._timer_factory(self._max_duration_s, self._auto_stop)
            if hasattr(self._duration_timer, "start"):
                self._duration_timer.start()
        return True

    def _auto_stop(self) -> None:
        if self._recording:
            self._stop_listeners()

    def stop(self, *, drop_trailing_click: bool = False) -> RecordingResult:
        # Stop accepting events before snapshotting to avoid capturing the stop click.
        self._recording = False
        events = list(self._events)
        result = convert_events(events, max_steps=self._max_events)
        self._stop_listeners()
        self._events.clear()
        steps = list(result.steps)
        # The UI "Stop & review" click can be captured as the final macro click.
        # Drop a trailing click (and its preceding delay) when present.
        if drop_trailing_click and steps and isinstance(steps[-1], ClickStep):
            steps.pop()
            if steps and isinstance(steps[-1], DelayStep):
                steps.pop()
        return RecordingResult(
            steps=tuple(steps),
            skipped_char_events=result.skipped_char_events,
            dropped_events=result.dropped_events,
            skipped_excluded=self.skipped_excluded,
        )

    def discard(self) -> None:
        self._stop_listeners()
        self._events.clear()

    def _stop_listeners(self) -> None:
        if self._started_at is not None:
            self._last_elapsed_s = max(0.0, self._clock() - self._started_at)
        self._recording = False
        if self._duration_timer is not None:
            with contextlib.suppress(Exception):
                self._duration_timer.cancel()
            self._duration_timer = None
        for listener in self._listeners:
            with contextlib.suppress(Exception):
                listener.stop()
        self._listeners = []
        self._pressed_modifiers.clear()

    def _now_ms(self) -> int:
        if self._started_at is None:
            return 0
        return int((self._clock() - self._started_at) * 1000)

    def _is_excluded(self) -> bool:
        if self._foreground_app is None or not self._excluded_apps:
            return False
        try:
            current = self._foreground_app()
        except Exception:
            return False
        return bool(current) and str(current).strip().lower() in self._excluded_apps

    def is_excluded(self) -> bool:
        """Public accessor used by the pill to show the exclusion state."""
        return self._is_excluded()

    def _append(self, event) -> None:
        if not self._recording:
            return
        if self._is_excluded():
            self.skipped_excluded += 1
            return
        if self.elapsed_s() > self._max_duration_s:
            self._stop_listeners()  # duration cap reached: keep buffer for stop() conversion
            return
        self._events.append(event)
        if len(self._events) >= self._max_events:
            self._stop_listeners()  # event cap reached: keep buffer for stop() conversion

    @staticmethod
    def _logical(x, y) -> tuple[int, int]:
        scale = _screen_scale_at(x, y, 1.0)
        return physical_to_logical(int(x), int(y), scale)

    def _on_mouse_click(self, x, y, button, pressed) -> None:
        lx, ly = self._logical(x, y)
        name = getattr(button, "name", None) or "left"
        self._append(
            MouseEvent(
                "press" if pressed else "release",
                lx,
                ly,
                MouseButton.from_value(str(name)),
                self._now_ms(),
            )
        )

    def _on_mouse_move(self, x, y) -> None:
        lx, ly = self._logical(x, y)
        self._append(MouseEvent("move", lx, ly, None, self._now_ms()))

    def _on_mouse_scroll(self, x, y, _dx, _dy) -> None:
        lx, ly = self._logical(x, y)
        self._append(MouseEvent("wheel", lx, ly, None, self._now_ms()))

    @staticmethod
    def _modifier_token(key) -> str | None:
        name = getattr(key, "name", None)
        if not isinstance(name, str) or not name:
            return None
        lowered = name.lower()
        if lowered.startswith("ctrl"):
            return "<ctrl>"
        if lowered.startswith("shift"):
            return "<shift>"
        if lowered.startswith("alt"):
            return "<alt>"
        if lowered.startswith(("cmd", "meta", "win", "super")):
            return "<cmd>"
        return None

    def _key_spec(self, key) -> tuple[str, bool] | None:
        """(spec, printable) for a key event, or None for modifiers/unknowns."""
        name = getattr(key, "name", None)
        if isinstance(name, str) and name:
            lowered = name.lower()
            if lowered.startswith(("ctrl", "shift", "alt", "cmd", "meta", "win", "super")):
                return None
            if lowered in _SPECIAL_NAMES:
                return (_SPECIAL_NAMES[lowered], False)
            if len(lowered) == 2 and lowered[0] == "f" and lowered[1].isdigit():
                return (lowered.upper(), False)
            if lowered.startswith("f") and lowered[1:].isdigit():
                return (lowered.upper(), False)
            return (name.title(), False)
        char = getattr(key, "char", None)
        if isinstance(char, str) and char:
            # On Windows, Ctrl+<letter> arrives as a control char (\x01..\x1a).
            # Treat those as command combos (recordable), not typed text.
            if self._pressed_modifiers:
                o = ord(char)
                if 1 <= o <= 26:
                    return (chr(ord("A") + o - 1), False)
                if o < 32 or o == 127:
                    vk = getattr(key, "vk", None)
                    if isinstance(vk, int) and 65 <= vk <= 90:
                        return (chr(vk), False)
                    return (f"Vk{o}", False)
                # Printable char while Shift is held (e.g. "A", "!") is typed text.
                only_shift = bool(self._pressed_modifiers) and self._pressed_modifiers.issubset(
                    {"<shift>"}
                )
                if only_shift:
                    return (char, True)
                # AltGr/other combos producing printable chars: keep as command.
                return (char, False)
            return (char, True)
        # Fallback for key codes without char/name (rare layouts).
        vk = getattr(key, "vk", None)
        if isinstance(vk, int):
            if 65 <= vk <= 90:
                return (chr(vk), False)
            if 48 <= vk <= 57:
                return (chr(vk), False)
            if 112 <= vk <= 135:
                return (f"F{vk - 111}", False)
        return None

    def _with_modifiers(self, spec: str) -> str:
        prefixes = [_MODIFIER_DISPLAY[m] for m in _MODIFIER_ORDER if m in self._pressed_modifiers]
        return "+".join([*prefixes, spec]) if prefixes else spec

    def _on_key_press(self, key) -> None:
        modifier = self._modifier_token(key)
        if modifier is not None:
            self._pressed_modifiers.add(modifier)
            return
        parsed = self._key_spec(key)
        if parsed is None:
            return
        spec, printable = parsed
        self._append(KeyEvent("press", self._with_modifiers(spec), self._now_ms(), printable))

    def _on_key_release(self, key) -> None:
        modifier = self._modifier_token(key)
        if modifier is not None:
            self._pressed_modifiers.discard(modifier)
            return
        parsed = self._key_spec(key)
        if parsed is None:
            return
        spec, printable = parsed
        self._append(KeyEvent("release", self._with_modifiers(spec), self._now_ms(), printable))
