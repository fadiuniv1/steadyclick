"""The click scheduler. Thread-safe, stoppable, and hard to misuse.

Invariants:
- Starts stopped; clicking only begins from an explicit start/toggle.
- At most one worker thread; clicks never overlap.
- stop()/panic_stop() set the stop event, join the worker, and only then
  return -- after they return, no further click will be sent. (A click
  already inside the OS call when stop is pressed cannot be retracted.)
- Drift is corrected, but a lagging worker never fires a catch-up burst.
- Errors fail safe: state becomes ERROR and the worker exits.
"""

from __future__ import annotations

import contextlib
import random
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace

from steadyclick.core.safety import (
    DEFAULT_INTERVAL_MS,
    HARD_MAX_CLICKS,
    HARD_MAX_DURATION_MS,
    clamp_interval,
    clamp_jitter,
    clamp_optional_limit,
    pattern_interval_ms,
)
from steadyclick.core.state import (
    ClickerSnapshot,
    ClickerState,
    ClickMode,
    ClickPattern,
    MouseButton,
    StopReason,
)


@dataclass(frozen=True, slots=True)
class ClickerConfig:
    interval_ms: int = DEFAULT_INTERVAL_MS
    button: MouseButton = MouseButton.LEFT
    max_clicks: int | None = None
    max_duration_ms: int | None = None
    jitter_ms: int = 0
    stop_when_unfocused: bool = False
    mode: str = "toggle"
    pattern: str = "steady"
    pattern_end_ms: int | None = None

    def sanitized(self) -> ClickerConfig:
        try:
            mode = ClickMode(str(self.mode)).value
        except ValueError:
            mode = ClickMode.TOGGLE.value
        try:
            pattern = ClickPattern(str(self.pattern)).value
        except ValueError:
            pattern = ClickPattern.STEADY.value
        max_clicks = clamp_optional_limit(self.max_clicks, hard_max=HARD_MAX_CLICKS)
        max_duration = clamp_optional_limit(self.max_duration_ms, hard_max=HARD_MAX_DURATION_MS)
        if mode == ClickMode.BURST.value and max_clicks is None:
            max_clicks = 10
        if mode == ClickMode.TIMED.value and max_duration is None:
            max_duration = 10_000
        pattern_end = (
            clamp_interval(self.pattern_end_ms) if self.pattern_end_ms is not None else None
        )
        return replace(
            self,
            interval_ms=clamp_interval(self.interval_ms),
            button=MouseButton.from_value(self.button),
            max_clicks=max_clicks,
            max_duration_ms=max_duration,
            jitter_ms=clamp_jitter(self.jitter_ms),
            mode=mode,
            pattern=pattern,
            pattern_end_ms=pattern_end,
        )


class Clicker:
    def __init__(
        self,
        mouse,
        on_snapshot: Callable[[ClickerSnapshot], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
        target_checker: Callable[[], bool] | None = None,
    ) -> None:
        self._mouse = mouse
        self._on_snapshot = on_snapshot
        self._clock = clock
        self._target_checker = target_checker

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._stop_event.set()
        self._thread: threading.Thread | None = None
        self._generation = 0
        self._shutdown = False

        self._state = ClickerState.STOPPED
        self._interval_ms = DEFAULT_INTERVAL_MS
        self._button = MouseButton.LEFT
        self._config: ClickerConfig | None = None
        self._clicks = 0
        self._started_at: float | None = None
        self._last_stop_reason = StopReason.NONE
        self._last_error: str | None = None

    # -- snapshot / notification -------------------------------------------------
    def snapshot(self) -> ClickerSnapshot:
        with self._lock:
            elapsed = 0
            if self._started_at is not None and self._state is ClickerState.RUNNING:
                elapsed = int((self._clock() - self._started_at) * 1000)
            elif self._started_at is not None and self._clicks:
                elapsed = self._elapsed_frozen_ms
            return ClickerSnapshot(
                state=self._state,
                interval_ms=self._interval_ms,
                button=self._button,
                clicks_this_run=self._clicks,
                elapsed_ms=max(0, elapsed),
                last_stop_reason=self._last_stop_reason,
                last_error=self._last_error,
                mode=self._config.mode if self._config is not None else "toggle",
                pattern=self._config.pattern if self._config is not None else "steady",
            )

    _elapsed_frozen_ms = 0

    def _notify(self) -> None:
        if self._on_snapshot is not None:
            # A broken listener must never break stopping.
            with suppress(Exception):
                self._on_snapshot(self.snapshot())

    # -- lifecycle ----------------------------------------------------------------
    def start(
        self, config: ClickerConfig | None = None, target_checker: Callable[[], bool] | None = None
    ) -> bool:
        if config is None:
            config = ClickerConfig(
                interval_ms=self.snapshot().interval_ms, button=self.snapshot().button
            )
        config = config.sanitized()
        with self._lock:
            if self._shutdown or self._state is ClickerState.RUNNING:
                return False
            self._generation += 1
            generation = self._generation
            self._config = config
            self._interval_ms = config.interval_ms
            self._button = config.button
            self._clicks = 0
            self._started_at = self._clock()
            self._elapsed_frozen_ms = 0
            self._last_error = None
            self._state = ClickerState.RUNNING
            self._stop_event = threading.Event()
            stop_event = self._stop_event
            self._thread = threading.Thread(
                target=self._run,
                args=(generation, config, stop_event),
                name="steadyclick-worker",
                daemon=True,
            )
            thread = self._thread
            self._run_target_checker = target_checker or self._target_checker
        thread.start()
        self._notify()
        return True

    def toggle(
        self, config: ClickerConfig | None = None, target_checker: Callable[[], bool] | None = None
    ) -> bool:
        with self._lock:
            running = self._state is ClickerState.RUNNING
        if running:
            self.stop()
            return False
        if config is None:
            config = ClickerConfig(interval_ms=self._interval_ms, button=self._button)
        return self.start(config, target_checker=target_checker)

    def stop(self, reason: StopReason = StopReason.USER) -> None:
        self._halt(reason)

    def panic_stop(self) -> None:
        self._halt(StopReason.PANIC)

    def _halt(self, reason: StopReason) -> None:
        with self._lock:
            thread = self._thread
            event = self._stop_event
            if self._state is ClickerState.RUNNING:
                self._state = ClickerState.STOPPING
                self._last_stop_reason = reason
            elif self._state is not ClickerState.ERROR:
                self._last_stop_reason = reason
            if self._started_at is not None:
                self._elapsed_frozen_ms = int((self._clock() - self._started_at) * 1000)
            button = self._button
        event.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        # Release anything this app may be holding, whatever path we took.
        with contextlib.suppress(Exception):
            self._mouse.release(button)
        with self._lock:
            if self._state is ClickerState.STOPPING:
                self._state = ClickerState.STOPPED
            self._thread = None
        self._notify()

    def shutdown(self) -> None:
        with self._lock:
            if self._shutdown:
                return
            self._shutdown = True
        self._halt(StopReason.SHUTDOWN)

    # -- live adjustments ---------------------------------------------------------
    def set_interval(self, interval_ms: int) -> None:
        with self._lock:
            self._interval_ms = clamp_interval(interval_ms)
        self._notify()

    def adjust_interval(self, delta_ms: int) -> None:
        with self._lock:
            self._interval_ms = clamp_interval(self._interval_ms + int(delta_ms))
        self._notify()

    def reset_interval(self) -> None:
        self.set_interval(DEFAULT_INTERVAL_MS)

    def set_button(self, button: MouseButton) -> None:
        with self._lock:
            self._button = MouseButton.from_value(button)
            if self._config is not None:
                self._config = replace(self._config, button=self._button)
        self._notify()

    def apply_config(self, config: ClickerConfig) -> None:
        """Push live limits/button/interval into a running (or next) run."""
        config = config.sanitized()
        with self._lock:
            self._interval_ms = config.interval_ms
            self._button = config.button
            if self._config is not None:
                self._config = replace(
                    self._config,
                    button=config.button,
                    max_clicks=config.max_clicks,
                    max_duration_ms=config.max_duration_ms,
                    jitter_ms=config.jitter_ms,
                    stop_when_unfocused=config.stop_when_unfocused,
                    mode=config.mode,
                    pattern=config.pattern,
                    pattern_end_ms=config.pattern_end_ms,
                )
        self._notify()

    # -- worker -------------------------------------------------------------------
    def _run(self, generation: int, config: ClickerConfig, stop_event: threading.Event) -> None:
        def stale() -> bool:
            with self._lock:
                return generation != self._generation or self._shutdown

        next_due = self._clock()
        error: str | None = None
        reason = StopReason.USER
        try:
            while not stop_event.is_set():
                now = self._clock()
                remaining = next_due - now
                if remaining > 0:
                    # Sleep in short slices so interval changes apply promptly
                    # and stop is responsive even at very long intervals.
                    if stop_event.wait(min(remaining, 0.01)):
                        break
                    continue

                with self._lock:
                    cfg = self._config or config
                    interval_ms = self._interval_ms
                    clicks = self._clicks
                    started_at = self._started_at or now

                if cfg.max_clicks is not None and clicks >= cfg.max_clicks:
                    reason = StopReason.LIMIT_CLICKS
                    break
                elapsed_ms = (now - started_at) * 1000
                if cfg.max_duration_ms is not None and elapsed_ms >= cfg.max_duration_ms:
                    reason = StopReason.LIMIT_DURATION
                    break
                checker = getattr(self, "_run_target_checker", None) or self._target_checker
                if cfg.stop_when_unfocused and checker is not None:
                    try:
                        valid = checker()
                    except Exception:
                        valid = False
                    if not valid:
                        reason = StopReason.TARGET_LOST
                        break
                if stale() or stop_event.is_set():
                    break

                self._mouse.click(cfg.button)

                with self._lock:
                    self._clicks += 1
                    clicks_now = self._clicks
                    self._elapsed_frozen_ms = int((self._clock() - started_at) * 1000)
                self._notify()

                jitter_s = 0.0
                if cfg.jitter_ms:
                    jitter_s = random.uniform(-cfg.jitter_ms, cfg.jitter_ms) / 1000.0
                effective_ms = pattern_interval_ms(
                    interval_ms, cfg.pattern_end_ms, cfg.pattern, clicks
                )
                step_s = max(0.001, effective_ms / 1000.0 + jitter_s)
                next_due += step_s
                now = self._clock()
                if next_due < now:
                    # We lagged (slow click, suspended machine, ...). Skip the
                    # missed beats instead of bursting to catch up.
                    next_due = now + step_s
                _ = clicks_now
        except Exception as exc:  # mouse failure etc. -> fail safe
            error = str(exc) or exc.__class__.__name__
            reason = StopReason.ERROR
        finally:
            with self._lock:
                if self._started_at is not None:
                    self._elapsed_frozen_ms = int((self._clock() - self._started_at) * 1000)
                if error is not None:
                    self._state = ClickerState.ERROR
                    self._last_error = error
                    self._last_stop_reason = StopReason.ERROR
                elif self._state in (ClickerState.RUNNING, ClickerState.STOPPING):
                    self._state = ClickerState.STOPPED
                    # _halt() already records USER/PANIC; only fill in limits.
                    if (
                        self._last_stop_reason in (StopReason.NONE, StopReason.USER)
                        and reason
                        in (
                            StopReason.LIMIT_CLICKS,
                            StopReason.LIMIT_DURATION,
                            StopReason.TARGET_LOST,
                        )
                        or reason is not StopReason.USER
                    ):
                        self._last_stop_reason = reason
            if error is not None:
                with contextlib.suppress(Exception):
                    self._mouse.release(self.snapshot().button)
            self._notify()
