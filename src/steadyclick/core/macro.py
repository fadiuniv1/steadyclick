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

from steadyclick.core.durations import format_duration_ms
from steadyclick.core.hotkeys import normalize_hotkey
from steadyclick.core.imaging import (
    MULTI_SCALES,
    MatchResult,
    best_template_match,
    find_all_matches,
    normalize_mask_color,
)
from steadyclick.core.pixels import (
    MAX_PALETTE_COLORS,
    ScreenFrame,
    clamp_rgb,
    clamp_tolerance,
    find_matching_pixel,
)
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
class ChordStep:
    """Press a key/chord, optionally hold it, then release."""

    spec: str = "Enter"
    hold_ms: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "spec", normalize_hotkey(str(self.spec)))
        object.__setattr__(self, "hold_ms", _clamp_int(self.hold_ms, 0, HARD_MAX_DELAY_MS, 0))

    def describe(self) -> str:
        if self.hold_ms:
            return f"Hold {self.spec} for {format_duration_ms(self.hold_ms)}"
        return f"Press chord {self.spec}"


@dataclass(frozen=True, slots=True)
class DelayStep:
    ms: int = 100

    def __post_init__(self) -> None:
        object.__setattr__(self, "ms", _clamp_int(self.ms, 0, HARD_MAX_DELAY_MS, 100))

    def describe(self) -> str:
        return f"Wait {format_duration_ms(self.ms)}"


@dataclass(frozen=True, slots=True)
class MoveStep:
    x: int = 0
    y: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "x", _clamp_int(self.x, 0, HARD_MAX_COORD, 0))
        object.__setattr__(self, "y", _clamp_int(self.y, 0, HARD_MAX_COORD, 0))

    def describe(self) -> str:
        return f"Move mouse to ({self.x}, {self.y})"


@dataclass(frozen=True, slots=True)
class FindColorStep:
    """Scan a screen region for any palette color; click the first match.

    V1 semantics: first matching pixel in reading order. No match means
    no click — `on_not_found="skip"` continues the macro, `"stop"` halts
    it with `StopReason.PIXEL_NOT_FOUND`.
    """

    button: MouseButton = MouseButton.LEFT
    region: tuple = (0, 0, 1, 1)
    palette: tuple = ((255, 0, 0),)
    tolerance: int = 0
    on_not_found: str = "skip"

    def __post_init__(self) -> None:
        object.__setattr__(self, "button", MouseButton.from_value(self.button))
        try:
            rx, ry, rw, rh = self.region
        except Exception:
            raise ValueError("FindColorStep region must be (x, y, width, height).") from None
        object.__setattr__(
            self,
            "region",
            (
                _clamp_int(rx, 0, HARD_MAX_COORD, 0),
                _clamp_int(ry, 0, HARD_MAX_COORD, 0),
                _clamp_int(rw, 1, HARD_MAX_COORD, 1),
                _clamp_int(rh, 1, HARD_MAX_COORD, 1),
            ),
        )
        palette = tuple(clamp_rgb(c) for c in (self.palette or ()))[:MAX_PALETTE_COLORS]
        if not palette:
            raise ValueError("FindColorStep needs at least one palette color.")
        object.__setattr__(self, "palette", palette)
        object.__setattr__(self, "tolerance", clamp_tolerance(self.tolerance))
        mode = str(self.on_not_found).lower()
        if mode not in ("skip", "stop"):
            raise ValueError(f"on_not_found must be 'skip' or 'stop', got {self.on_not_found!r}.")
        object.__setattr__(self, "on_not_found", mode)

    def describe(self) -> str:
        x, y, w, h = self.region
        return (
            f"Find {len(self.palette)} color(s) in ({x},{y},{w}x{h}) -> click {self.button.value}"
        )


@dataclass(frozen=True, slots=True)
class ImageMatchStep:
    """Find a captured template image in a region and click it.

    Similarity is scored by `core.imaging.best_template_match`; the best
    match at or above `threshold` is clicked (center by default). Below
    threshold: skip the step or halt the macro (`on_not_found`).
    """

    button: MouseButton = MouseButton.LEFT
    region: tuple = (0, 0, 300, 180)
    template: str = "screenshot.png"
    threshold: float = 0.90
    click_at: str = "center"
    offset_x: int = 0
    offset_y: int = 0
    on_not_found: str = "skip"
    scale_mode: str = "single"
    grayscale: bool = False
    mask_color: tuple | None = None
    match_choice: str = "best"

    def __post_init__(self) -> None:
        object.__setattr__(self, "button", MouseButton.from_value(self.button))
        scale_mode = str(self.scale_mode).lower()
        if scale_mode not in ("single", "multi"):
            raise ValueError(f"scale_mode must be 'single' or 'multi', got {self.scale_mode!r}.")
        object.__setattr__(self, "scale_mode", scale_mode)
        object.__setattr__(self, "grayscale", bool(self.grayscale))
        try:
            rx, ry, rw, rh = self.region
        except Exception:
            raise ValueError("ImageMatchStep region must be (x, y, width, height).") from None
        object.__setattr__(
            self,
            "region",
            (
                _clamp_int(rx, 0, HARD_MAX_COORD, 0),
                _clamp_int(ry, 0, HARD_MAX_COORD, 0),
                _clamp_int(rw, 1, HARD_MAX_COORD, 1),
                _clamp_int(rh, 1, HARD_MAX_COORD, 1),
            ),
        )
        name = str(self.template).strip()
        if not name:
            raise ValueError("ImageMatchStep needs a template image name.")
        object.__setattr__(self, "template", name)
        threshold = self.threshold
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            threshold = 0.90
        object.__setattr__(self, "threshold", max(0.0, min(1.0, float(threshold))))
        mode = str(self.click_at).lower()
        if mode not in ("center", "top_left", "custom"):
            raise ValueError(f"click_at must be center/top_left/custom, got {self.click_at!r}.")
        object.__setattr__(self, "click_at", mode)
        object.__setattr__(
            self, "offset_x", _clamp_int(self.offset_x, -HARD_MAX_COORD, HARD_MAX_COORD, 0)
        )
        object.__setattr__(
            self, "offset_y", _clamp_int(self.offset_y, -HARD_MAX_COORD, HARD_MAX_COORD, 0)
        )
        not_found = str(self.on_not_found).lower()
        if not_found not in ("skip", "stop"):
            raise ValueError(f"on_not_found must be 'skip' or 'stop', got {self.on_not_found!r}.")
        object.__setattr__(self, "on_not_found", not_found)
        choice = str(self.match_choice).lower()
        if choice not in ("best", "nearest"):
            raise ValueError(
                f"match_choice must be 'best' or 'nearest', got {self.match_choice!r}."
            )
        object.__setattr__(self, "match_choice", choice)
        if self.mask_color is not None:
            if not isinstance(self.mask_color, (tuple, list)) or len(self.mask_color) != 3:
                raise ValueError(f"mask_color must be a 3-item sequence, got {self.mask_color!r}.")
            if not all(isinstance(c, int) and not isinstance(c, bool) for c in self.mask_color):
                raise ValueError(f"mask_color must contain ints, got {self.mask_color!r}.")
            object.__setattr__(self, "mask_color", tuple(self.mask_color))

    def describe(self) -> str:
        x, y, w, h = self.region
        return f"Find image in ({x},{y},{w}x{h}) -> click {self.button.value}"

    def click_point(self, match: MatchResult) -> tuple[int, int]:
        """Frame-local device-pixel point to click for a match."""
        if self.click_at == "top_left":
            return (match.x, match.y)
        if self.click_at == "custom":
            return (match.x + self.offset_x, match.y + self.offset_y)
        return (match.x + match.width // 2, match.y + match.height // 2)


@dataclass(frozen=True, slots=True)
class SectionStep:
    """A named chapter header in a macro. Never executes."""

    name: str = "Section"

    def __post_init__(self) -> None:
        cleaned = str(self.name).strip()
        if not cleaned:
            raise ValueError("Section name must not be empty.")
        object.__setattr__(self, "name", cleaned)

    def describe(self) -> str:
        return f"Section: {self.name}"


def step_display_label(step) -> str:
    """Short human-friendly label for list UIs (no raw coordinate dumps)."""
    if isinstance(step, ClickStep):
        if step.x is None or step.y is None:
            return f"Click {step.button.value}"
        return f"Click {step.button.value} (fixed position)"
    if isinstance(step, MoveStep):
        return "Move mouse"
    if isinstance(step, FindColorStep):
        n = len(step.palette)
        suffix = "s" if n != 1 else ""
        return f"Pixel search ({n} color{suffix}) \u2192 click {step.button.value}"
    if isinstance(step, ImageMatchStep):
        return f"Image search \u2192 click {step.button.value}"
    if isinstance(step, SectionStep):
        return step.describe()
    return step.describe()


MacroStep = (
    ClickStep
    | KeyStep
    | ChordStep
    | DelayStep
    | MoveStep
    | FindColorStep
    | ImageMatchStep
    | SectionStep
)


def step_to_dict(step) -> dict:
    if isinstance(step, ClickStep):
        data = {"type": "click", "button": step.button.value}
        if step.is_fixed:
            data["x"] = step.x
            data["y"] = step.y
        return data
    if isinstance(step, KeyStep):
        return {"type": "key", "spec": step.spec}
    if isinstance(step, ChordStep):
        return {"type": "chord", "spec": step.spec, "hold_ms": step.hold_ms}
    if isinstance(step, DelayStep):
        return {"type": "delay", "ms": step.ms}
    if isinstance(step, MoveStep):
        return {"type": "move", "x": step.x, "y": step.y}
    if isinstance(step, FindColorStep):
        x, y, w, h = step.region
        return {
            "type": "find_color",
            "button": step.button.value,
            "region": {"x": x, "y": y, "width": w, "height": h},
            "palette": [list(color) for color in step.palette],
            "tolerance": step.tolerance,
            "on_not_found": step.on_not_found,
        }
    if isinstance(step, SectionStep):
        return {"type": "section", "name": step.name}
    if isinstance(step, ImageMatchStep):
        x, y, w, h = step.region
        return {
            "type": "image",
            "button": step.button.value,
            "region": {"x": x, "y": y, "width": w, "height": h},
            "template": step.template,
            "threshold": step.threshold,
            "click_at": step.click_at,
            "offset_x": step.offset_x,
            "offset_y": step.offset_y,
            "on_not_found": step.on_not_found,
            "scale_mode": step.scale_mode,
            "grayscale": step.grayscale,
            "mask_color": list(step.mask_color) if step.mask_color is not None else None,
            "match_choice": step.match_choice,
        }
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
    if kind == "chord":
        spec = data.get("spec")
        if not isinstance(spec, str) or not spec.strip():
            raise ValueError("Chord step needs a non-empty 'spec'.")
        return ChordStep(spec, hold_ms=data.get("hold_ms", 0))
    if kind == "delay":
        return DelayStep(data.get("ms", 100))
    if kind == "move":
        return MoveStep(data.get("x", 0), data.get("y", 0))
    if kind == "find_color":
        region_data = data.get("region")
        if not isinstance(region_data, dict):
            raise ValueError("Find-color step needs a 'region' object.")
        palette_data = data.get("palette")
        if not isinstance(palette_data, (list, tuple)) or not palette_data:
            raise ValueError("Find-color step needs a non-empty 'palette' list.")
        return FindColorStep(
            MouseButton.from_value(data.get("button")),
            region=(
                region_data.get("x", 0),
                region_data.get("y", 0),
                region_data.get("width", 1),
                region_data.get("height", 1),
            ),
            palette=tuple(tuple(color) for color in palette_data),
            tolerance=data.get("tolerance", 0),
            on_not_found=str(data.get("on_not_found") or "skip"),
        )
    if kind == "section":
        return SectionStep(str(data.get("name") or "Section"))
    if kind == "image":
        region_data = data.get("region")
        if not isinstance(region_data, dict):
            raise ValueError("Image step needs a 'region' object.")
        return ImageMatchStep(
            MouseButton.from_value(data.get("button")),
            region=(
                region_data.get("x", 0),
                region_data.get("y", 0),
                region_data.get("width", 1),
                region_data.get("height", 1),
            ),
            template=str(data.get("template") or ""),
            threshold=data.get("threshold", 0.90),
            click_at=str(data.get("click_at") or "center"),
            offset_x=data.get("offset_x", 0),
            offset_y=data.get("offset_y", 0),
            on_not_found=str(data.get("on_not_found") or "skip"),
            scale_mode=str(data.get("scale_mode") or "single"),
            grayscale=bool(data.get("grayscale", False)),
            mask_color=data.get("mask_color"),
            match_choice=str(data.get("match_choice") or "best"),
        )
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
    dry_run: bool = False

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
        screen=None,
        template_loader=None,
        templates_dir=None,
    ) -> None:
        self._mouse = mouse
        self._keyboard = keyboard
        self._screen = screen
        self._pending_stop_reason: StopReason | None = None
        self._template_loader = template_loader
        self._templates_dir = templates_dir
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
        self._dry_run = False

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
                dry_run=self._dry_run,
            )

    def mouse_position(self) -> tuple[int, int]:
        """Current mouse position (for the panel's From-cursor helper)."""
        return self._mouse.position()

    def capture_region(self, region: tuple) -> ScreenFrame:
        """Screenshot one region via the injected screen adapter (no clicking)."""
        if self._screen is None:
            raise RuntimeError("Screen capture is not available in this runner.")
        return self._screen.capture(tuple(region))

    def find_color_match(
        self, region: tuple, palette: tuple, tolerance: int = 0
    ) -> tuple[int, int] | None:
        """Global logical coordinates of the first match, or None (never clicks)."""
        frame = self.capture_region(region)
        match = find_matching_pixel(frame, palette, tolerance)
        if match is None:
            return None
        return self._global_match(frame, match)

    def load_template(self, name: str) -> ScreenFrame:
        """Load a template frame by name via the injected loader or disk."""
        if self._template_loader is not None:
            return self._template_loader(name)
        from pathlib import Path

        from steadyclick.core.profiles import default_macros_path
        from steadyclick.core.screen import load_image_frame

        base = (
            Path(self._templates_dir)
            if self._templates_dir
            else (default_macros_path().parent / "templates")
        )
        return load_image_frame(base / Path(str(name)).name)

    def template_search(
        self,
        region: tuple,
        template_name: str,
        scales: tuple[float, ...] = (1.0,),
        grayscale: bool = False,
    ) -> tuple[ScreenFrame, MatchResult | None]:
        """Capture `region` and find the best template match (never clicks)."""
        frame = self.capture_region(region)
        template = self.load_template(template_name)
        return frame, best_template_match(frame, template, scales=scales, grayscale=grayscale)

    @staticmethod
    def _global_match(frame: ScreenFrame, match: tuple[int, int]) -> tuple[int, int]:
        scale = frame.pixel_scale or 1.0
        return (
            frame.origin_x + int(round(match[0] / scale)),
            frame.origin_y + int(round(match[1] / scale)),
        )

    def _notify(self) -> None:
        if self._on_snapshot is not None:
            with suppress(Exception):
                self._on_snapshot(self.snapshot())

    def start(self, macro: Macro, dry_run: bool = False) -> bool:
        if not any(not isinstance(s, SectionStep) for s in macro.steps):
            return False
        with self._lock:
            if self._shutdown or self._state is MacroState.RUNNING:
                return False
            self._dry_run = bool(dry_run)
            self._generation += 1
            generation = self._generation
            self._state = MacroState.RUNNING
            self._step_index = 0
            self._loops_done = 0
            self._steps_done = 0
            self._started_at = self._clock()
            self._elapsed_frozen_ms = 0
            self._last_error = None
            self._pending_stop_reason = None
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
            if self._dry_run:
                return True  # rehearsal only: capture/timing, no real input
            if step.is_fixed:
                self._mouse.move(step.x, step.y)
            self._mouse.click(step.button)
        elif isinstance(step, KeyStep):
            if self._dry_run:
                return True
            self._keyboard.tap(step.spec)
        elif isinstance(step, ChordStep):
            return self._execute_chord(step, stop_event)
        elif isinstance(step, MoveStep):
            if self._dry_run:
                return True
            self._mouse.move(step.x, step.y)
        elif isinstance(step, FindColorStep):
            return self._execute_find_color(step, stop_event)
        elif isinstance(step, ImageMatchStep):
            return self._execute_image_match(step, stop_event)
        elif isinstance(step, DelayStep):
            return not stop_event.wait(step.ms / 1000.0)
        else:
            raise TypeError(f"Unknown macro step: {step!r}")
        return True

    def _execute_chord(self, step: ChordStep, stop_event: threading.Event) -> bool:
        if self._dry_run:
            return True
        self._keyboard.press(step.spec)
        try:
            # Stopped mid-hold returns False; the finally still releases.
            return not step.hold_ms or not stop_event.wait(step.hold_ms / 1000.0)
        finally:
            self._keyboard.release(step.spec)

    def _execute_find_color(self, step: FindColorStep, stop_event: threading.Event) -> bool:
        if stop_event.is_set():
            return False
        frame = self.capture_region(step.region)  # may raise -> ERROR, no click
        if stop_event.is_set():
            return False  # panic landed during capture: match is stale, never click
        match = find_matching_pixel(frame, step.palette, step.tolerance)
        if match is None:
            if step.on_not_found == "stop":
                self._pending_stop_reason = StopReason.PIXEL_NOT_FOUND
                return False
            return True
        if stop_event.is_set():
            return False
        if self._dry_run:
            return True  # capture/match evaluated, but nothing is clicked
        global_x, global_y = self._global_match(frame, match)
        self._last_button = step.button
        self._mouse.move(global_x, global_y)
        self._mouse.click(step.button)
        return True

    def _execute_image_match(self, step: ImageMatchStep, stop_event: threading.Event) -> bool:
        if stop_event.is_set():
            return False
        frame = self.capture_region(step.region)  # may raise -> ERROR, no click
        if stop_event.is_set():
            return False
        template = self.load_template(step.template)  # may raise -> ERROR, no click
        if stop_event.is_set():
            return False
        mask_color = normalize_mask_color(step.mask_color)
        if step.match_choice == "nearest":
            # All placements at/above threshold, then pick the one
            # nearest to the region center.
            matches = find_all_matches(
                frame, template, threshold=step.threshold, mask_color=mask_color
            )
            if not matches:
                if step.on_not_found == "stop":
                    self._pending_stop_reason = StopReason.TEMPLATE_NOT_FOUND
                    return False
                return True
            rx, ry, rw, rh = step.region
            cx = rx + rw // 2
            cy = ry + rh // 2
            best = min(
                matches,
                key=lambda m: (m.x + m.width // 2 - cx) ** 2 + (m.y + m.height // 2 - cy) ** 2,
            )
        else:
            best = best_template_match(
                frame,
                template,
                scales=MULTI_SCALES if step.scale_mode == "multi" else (1.0,),
                grayscale=step.grayscale,
                mask_color=mask_color,
            )
            if best is None or best.score < step.threshold:
                if step.on_not_found == "stop":
                    self._pending_stop_reason = StopReason.TEMPLATE_NOT_FOUND
                    return False
                return True
        if stop_event.is_set() or self._dry_run:
            return not stop_event.is_set()
        global_x, global_y = self._global_match(frame, step.click_point(best))
        self._last_button = step.button
        self._mouse.move(global_x, global_y)
        self._mouse.click(step.button)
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
                    if isinstance(step, SectionStep):
                        continue  # chapter header: not executed, not counted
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
                    elif self._pending_stop_reason is not None and not stop_event.is_set():
                        # Natural halt (e.g. find-color miss with on_not_found=stop);
                        # a user/panic halt sets the event and wins instead.
                        self._last_stop_reason = self._pending_stop_reason
            self._release_all()
            self._notify()
