"""Parse and format durations: milliseconds, seconds, minutes, hours.

Config and macro files keep integers in milliseconds. These helpers only
translate human input/display, and never raise the hard safety caps.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_UNIT_MS: dict[str, int] = {
    "ms": 1,
    "msec": 1,
    "msecs": 1,
    "millisecond": 1,
    "milliseconds": 1,
    "s": 1_000,
    "sec": 1_000,
    "secs": 1_000,
    "second": 1_000,
    "seconds": 1_000,
    "m": 60_000,
    "min": 60_000,
    "mins": 60_000,
    "minute": 60_000,
    "minutes": 60_000,
    "h": 3_600_000,
    "hr": 3_600_000,
    "hrs": 3_600_000,
    "hour": 3_600_000,
    "hours": 3_600_000,
}

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_TOKEN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([a-z]*)")
_PARTIAL_TOKEN_RE = re.compile(r"(\d+(?:\.\d*)?|\.\d+)\s*([a-z]*)")

_DEFAULT_UNITS = {"ms": "ms", "s": "s", "sec": "s", "min": "min", "m": "min", "h": "h"}


def _unit_factor(unit: str) -> int:
    key = unit.strip().lower()
    if key not in _UNIT_MS:
        raise ValueError(f"Unknown duration unit: {unit!r}")
    return _UNIT_MS[key]


def _round_ms(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


def parse_duration_ms(
    text: str,
    *,
    default_unit: str = "ms",
    min_ms: int | None = None,
    max_ms: int | None = None,
) -> int:
    """Parse ``250 ms`` / ``2 s`` / ``1 min 30 s`` / ``1:30`` into milliseconds.

    A bare number uses ``default_unit``. Raises ValueError on invalid text.
    When bounds are supplied the result is clamped into them.
    """
    if not isinstance(text, str):
        raise ValueError("Duration must be text.")
    raw = " ".join(text.strip().lower().split())
    if not raw:
        raise ValueError("Enter a duration.")
    default_key = _DEFAULT_UNITS.get(default_unit.strip().lower())
    if default_key is None:
        raise ValueError(f"Unknown default unit: {default_unit!r}")
    default_factor = _UNIT_MS[default_key]

    if ":" in raw:
        parts = raw.split(":")
        if len(parts) not in (2, 3) or not all(re.fullmatch(r"\d+", p) for p in parts):
            raise ValueError(f"Invalid duration: {text!r}")
        if len(parts) == 2:
            minutes, seconds = int(parts[0]), int(parts[1])
            if seconds >= 60:
                raise ValueError("Seconds in m:ss must be below 60.")
            total = Decimal(minutes * 60_000 + seconds * 1_000)
        else:
            hours, minutes, seconds = int(parts[0]), int(parts[1]), int(parts[2])
            if minutes >= 60 or seconds >= 60:
                raise ValueError("Minutes/seconds in h:mm:ss must be below 60.")
            total = Decimal(hours * 3_600_000 + minutes * 60_000 + seconds * 1_000)
    else:
        total = Decimal(0)
        pos = 0
        tokens = 0
        while pos < len(raw):
            while pos < len(raw) and raw[pos].isspace():
                pos += 1
            if pos >= len(raw):
                break
            match = _TOKEN_RE.match(raw, pos)
            if match is None:
                raise ValueError(f"Invalid duration: {text!r}")
            number_text, unit = match.group(1), match.group(2)
            rest = raw[match.end() :].strip()
            if unit:
                try:
                    factor = _unit_factor(unit)
                    value = Decimal(number_text)
                except InvalidOperation:
                    raise ValueError(f"Invalid duration: {text!r}") from None
                total += value * factor
                pos = match.end()
            else:
                # A bare number is only valid as the entire expression.
                if tokens or rest:
                    raise ValueError(f"Invalid duration: {text!r}")
                total = Decimal(number_text) * default_factor
                pos = len(raw)
            tokens += 1
        if not tokens:
            raise ValueError(f"Invalid duration: {text!r}")

    ms = _round_ms(total)
    if min_ms is not None:
        ms = max(min_ms, ms)
    if max_ms is not None:
        ms = min(max_ms, ms)
    return ms


def _seconds_text(ms: int) -> str:
    whole, frac = divmod(ms, 1_000)
    if frac == 0:
        return str(whole)
    return f"{whole}.{frac:03d}".rstrip("0")


def format_duration_ms(ms: int) -> str:
    """Compact human form: ``250 ms``, ``1.5 s``, ``1 min 30 s``, ``1 h``."""
    ms = max(0, int(ms))
    if ms < 1_000:
        return f"{ms} ms"
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours} h")
    if minutes:
        parts.append(f"{minutes} min")
    if rem:
        parts.append(f"{_seconds_text(rem)} s")
    return " ".join(parts)


def _is_intermediate(raw: str) -> bool:
    if ":" in raw:
        return bool(re.fullmatch(r"\d+(?::\d*){0,2}:?", raw))
    pos = 0
    while pos < len(raw):
        while pos < len(raw) and raw[pos].isspace():
            pos += 1
        if pos >= len(raw):
            break
        match = _PARTIAL_TOKEN_RE.match(raw, pos)
        if match is None:
            return False
        _number, unit = match.group(1), match.group(2)
        pos = match.end()
        if unit:
            if unit in _UNIT_MS:
                continue
            # A trailing partial unit (e.g. "1 mi" for "1 min") may still be typed.
            return bool(pos >= len(raw) and any(alias.startswith(unit) for alias in _UNIT_MS))
        # A unitless number followed by nothing may still get a unit.
        return not raw[pos:].strip()
    return True


def duration_input_state(text: str, *, default_unit: str = "ms") -> str:
    """Return ``acceptable``, ``intermediate``, or ``invalid`` for live validation."""
    try:
        parse_duration_ms(text, default_unit=default_unit)
    except ValueError:
        raw = " ".join(str(text).strip().lower().split())
        if not raw:
            return "intermediate"
        return "intermediate" if _is_intermediate(raw) else "invalid"
    return "acceptable"
