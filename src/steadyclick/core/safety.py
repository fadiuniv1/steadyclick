"""Hard safety limits. Nothing in the app may exceed these."""

from __future__ import annotations

DEFAULT_INTERVAL_MS = 100
MIN_INTERVAL_MS = 50
MAX_INTERVAL_MS = 5_000
STEP_MS = 10

DEFAULT_MAX_DURATION_MS = 60_000
DEFAULT_MAX_CLICKS = 1_000

HARD_MAX_DURATION_MS = 3_600_000  # one hour
HARD_MAX_CLICKS = 100_000
HARD_MAX_JITTER_MS = 250


def clamp_interval(value: object) -> int:
    """Clamp an interval to a safe range. Non-numeric input -> default."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DEFAULT_INTERVAL_MS
    ivalue = int(value)
    return max(MIN_INTERVAL_MS, min(MAX_INTERVAL_MS, ivalue))


def clamp_optional_limit(value: object, *, hard_max: int) -> int | None:
    """None stays None (disabled); anything else is clamped into [1, hard_max]."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(1, min(hard_max, int(value)))


def clamp_jitter(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, min(HARD_MAX_JITTER_MS, int(value)))


def pattern_interval_ms(
    base_ms: int,
    end_ms: int | None,
    pattern: str,
    clicks_done: int,
) -> int:
    """Effective interval for the next click under a pattern.

    steady: always base. ramp_up/ramp_down: linear base->end over the
    first 100 clicks, then hold end. pulse: 10 clicks at base, 5 clicks
    at 5x base, repeating. Unknown patterns fall back to steady. The
    result is always clamped to [MIN_INTERVAL_MS, MAX_INTERVAL_MS].
    """
    base = clamp_interval(base_ms)
    clicks = max(0, int(clicks_done))
    if pattern == "pulse":
        phase = clicks % 15
        return base if phase < 10 else clamp_interval(base * 5)
    if pattern in ("ramp_up", "ramp_down"):
        end = clamp_interval(end_ms) if end_ms is not None else base
        if clicks >= 100:
            return end
        value = base + (end - base) * (clicks / 100.0)
        return clamp_interval(int(round(value)))
    return base


def clicks_per_second(interval_ms: int) -> float:
    interval_ms = clamp_interval(interval_ms)
    return 1000.0 / interval_ms
