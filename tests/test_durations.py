import pytest

from steadyclick.core.durations import (
    duration_input_state,
    format_duration_ms,
    parse_duration_ms,
)
from steadyclick.core.macro import ChordStep, DelayStep


def test_parse_units_and_compound_values():
    assert parse_duration_ms("500 ms") == 500
    assert parse_duration_ms("2 s") == 2_000
    assert parse_duration_ms("1.5 s") == 1_500
    assert parse_duration_ms("1 min") == 60_000
    assert parse_duration_ms("1m 30s") == 90_000
    assert parse_duration_ms("1 minute 30 seconds") == 90_000
    assert parse_duration_ms("1:30") == 90_000
    assert parse_duration_ms("1:02:03") == 3_723_000
    assert parse_duration_ms("1 h") == 3_600_000


def test_parse_bare_number_uses_field_default_unit():
    assert parse_duration_ms("250") == 250
    assert parse_duration_ms("30", default_unit="s") == 30_000
    assert parse_duration_ms("1.5", default_unit="s") == 1_500
    assert parse_duration_ms("2", default_unit="min") == 120_000


def test_parse_clamps_to_requested_bounds():
    assert parse_duration_ms("2 h", max_ms=60_000) == 60_000
    assert parse_duration_ms("500 ms", min_ms=1_000) == 1_000
    assert parse_duration_ms("45 s", min_ms=1_000, max_ms=3_600_000) == 45_000


@pytest.mark.parametrize(
    "bad",
    ["", "   ", "soon", "-5 s", "1:75", "1:70:00", "1 banana", "1m junk", "1 30", "."],
)
def test_parse_rejects_invalid_text(bad):
    with pytest.raises(ValueError):
        parse_duration_ms(bad)


@pytest.mark.parametrize(
    ("ms", "text"),
    [
        (0, "0 ms"),
        (250, "250 ms"),
        (1_500, "1.5 s"),
        (60_000, "1 min"),
        (90_000, "1 min 30 s"),
        (61_500, "1 min 1.5 s"),
        (3_600_000, "1 h"),
    ],
)
def test_format_uses_compact_human_units(ms, text):
    assert format_duration_ms(ms) == text


def test_format_parse_round_trip_preserves_ms():
    for ms in (0, 5, 250, 999, 1_000, 1_250, 1_500, 59_999, 60_000, 90_500, 3_600_000):
        assert parse_duration_ms(format_duration_ms(ms)) == ms
        assert parse_duration_ms(format_duration_ms(ms), default_unit="s") == ms


def test_input_state_accepts_complete_and_intermediate_prefixes():
    assert duration_input_state("1m 30s") == "acceptable"
    assert duration_input_state("30", default_unit="s") == "acceptable"
    assert duration_input_state("") == "intermediate"
    assert duration_input_state("1.") == "intermediate"
    assert duration_input_state("1m 3") == "intermediate"
    assert duration_input_state("1:") == "intermediate"
    assert duration_input_state("1 mi") == "intermediate"  # prefix of "min"/"ms" aliases
    assert duration_input_state("garbage") == "invalid"
    assert duration_input_state("1 banana") == "invalid"


def test_step_descriptions_use_human_duration_units():
    assert DelayStep(250).describe() == "Wait 250 ms"
    assert DelayStep(1_500).describe() == "Wait 1.5 s"
    assert ChordStep("Ctrl+K", hold_ms=1_500).describe() == "Hold Ctrl+K for 1.5 s"
    assert ChordStep("Ctrl+K", hold_ms=60_000).describe() == "Hold Ctrl+K for 1 min"
    assert ChordStep("Enter").describe() == "Press chord Enter"
