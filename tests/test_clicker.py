import time

import pytest

from fakes import FakeMouse, wait_until
from steadyclick.core.clicker import Clicker, ClickerConfig
from steadyclick.core.safety import MAX_INTERVAL_MS, MIN_INTERVAL_MS
from steadyclick.core.state import ClickerState, MouseButton, StopReason


def cfg(**kw):
    base = dict(interval_ms=50, button=MouseButton.LEFT, max_clicks=None, max_duration_ms=None)
    base.update(kw)
    return ClickerConfig(**base)


@pytest.fixture
def mouse():
    return FakeMouse()


@pytest.fixture
def clicker(mouse):
    c = Clicker(mouse)
    yield c
    c.shutdown()


def test_starts_stopped_and_does_not_click(clicker, mouse):
    assert clicker.snapshot().state is ClickerState.STOPPED
    time.sleep(0.15)
    assert mouse.count == 0


def test_start_clicks_left_at_interval(clicker, mouse):
    assert clicker.start(cfg())
    assert wait_until(lambda: mouse.count >= 5)
    clicker.stop()
    assert mouse.count >= 5
    assert all(b is MouseButton.LEFT for b in mouse.clicks)


def test_no_clicks_after_stop_returns(clicker, mouse):
    clicker.start(cfg())
    assert wait_until(lambda: mouse.count >= 3)
    clicker.stop()
    assert clicker.snapshot().state is ClickerState.STOPPED
    n = mouse.count
    time.sleep(0.2)
    assert mouse.count == n


def test_toggle(clicker, mouse):
    clicker.toggle(cfg())
    assert wait_until(lambda: mouse.count >= 2)
    clicker.toggle()
    assert clicker.snapshot().state is ClickerState.STOPPED
    n = mouse.count
    time.sleep(0.15)
    assert mouse.count == n


def test_start_while_running_does_not_double_click(clicker, mouse):
    clicker.start(cfg())
    clicker.start(cfg())
    # count in 0.4s should be roughly single worker at 50ms (<20), not double
    time.sleep(0.4)
    clicker.stop()
    assert 4 <= mouse.count <= 14


def test_panic_stop_wins_and_releases(clicker, mouse):
    clicker.start(cfg())
    assert wait_until(lambda: mouse.count >= 2)
    clicker.panic_stop()
    snap = clicker.snapshot()
    assert snap.state is ClickerState.STOPPED
    assert snap.last_stop_reason is StopReason.PANIC
    assert MouseButton.LEFT in mouse.released
    n = mouse.count
    time.sleep(0.15)
    assert mouse.count == n
    # panic while stopped is harmless
    clicker.panic_stop()


def test_max_clicks_stops(clicker, mouse):
    clicker.start(cfg(max_clicks=5))
    assert wait_until(lambda: clicker.snapshot().state is ClickerState.STOPPED)
    time.sleep(0.15)
    assert mouse.count == 5
    assert clicker.snapshot().last_stop_reason is StopReason.LIMIT_CLICKS


def test_max_duration_stops(clicker, mouse):
    clicker.start(cfg(max_duration_ms=200))
    assert wait_until(lambda: clicker.snapshot().state is ClickerState.STOPPED)
    assert mouse.count >= 2
    assert clicker.snapshot().last_stop_reason is StopReason.LIMIT_DURATION


def test_right_and_middle_buttons(clicker, mouse):
    clicker.start(cfg(button=MouseButton.RIGHT))
    assert wait_until(lambda: mouse.count >= 2)
    clicker.stop()
    assert all(b is MouseButton.RIGHT for b in mouse.clicks)


def test_interval_clamping_and_adjust(clicker):
    assert clicker.snapshot().interval_ms == 100
    clicker.set_interval(1)
    assert clicker.snapshot().interval_ms == MIN_INTERVAL_MS
    clicker.set_interval(999999)
    assert clicker.snapshot().interval_ms == MAX_INTERVAL_MS
    clicker.reset_interval()
    assert clicker.snapshot().interval_ms == 100
    clicker.adjust_interval(-10)
    assert clicker.snapshot().interval_ms == 90
    clicker.adjust_interval(10_000)
    assert clicker.snapshot().interval_ms == MAX_INTERVAL_MS


def test_speed_change_does_not_start_clicking(clicker, mouse):
    clicker.adjust_interval(-10)
    clicker.reset_interval()
    time.sleep(0.15)
    assert mouse.count == 0
    assert clicker.snapshot().state is ClickerState.STOPPED


def test_target_lost_stops_before_click():
    mouse = FakeMouse()
    calls = {"n": 0}

    def checker():
        calls["n"] += 1
        return calls["n"] <= 2

    c = Clicker(mouse, target_checker=checker)
    try:
        c.start(cfg(stop_when_unfocused=True))
        assert wait_until(lambda: c.snapshot().state is ClickerState.STOPPED)
        assert mouse.count <= 3
        assert c.snapshot().last_stop_reason is StopReason.TARGET_LOST
    finally:
        c.shutdown()


def test_mouse_error_stops_safely():
    mouse = FakeMouse(fail_after=2)
    c = Clicker(mouse)
    try:
        c.start(cfg())
        assert wait_until(lambda: c.snapshot().state is ClickerState.ERROR)
        assert "synthetic" in (c.snapshot().last_error or "")
        n = mouse.count
        time.sleep(0.15)
        assert mouse.count == n
        # can start again after an error
        mouse.fail_after = None
        c.start(cfg())
        assert wait_until(lambda: mouse.count > n)
        c.stop()
    finally:
        c.shutdown()


def test_shutdown_is_idempotent_and_final(clicker, mouse):
    clicker.start(cfg())
    assert wait_until(lambda: mouse.count >= 2)
    clicker.shutdown()
    clicker.shutdown()
    assert clicker.start(cfg()) is False
    clicker.toggle(cfg())
    time.sleep(0.15)
    assert clicker.snapshot().state is ClickerState.STOPPED


def test_set_button_while_running(clicker, mouse):
    clicker.start(cfg())
    assert wait_until(lambda: mouse.count >= 2)
    clicker.set_button(MouseButton.MIDDLE)
    assert wait_until(lambda: MouseButton.MIDDLE in mouse.clicks)
    clicker.stop()
    assert mouse.clicks[-1] is MouseButton.MIDDLE


def test_pattern_interval_table():
    from steadyclick.core.safety import pattern_interval_ms

    assert pattern_interval_ms(300, 50, "steady", 0) == 300
    assert pattern_interval_ms(300, 50, "steady", 999) == 300
    # Ramp up: 300 -> 50 linear over the first 100 clicks, then holds.
    assert pattern_interval_ms(300, 50, "ramp_up", 0) == 300
    assert pattern_interval_ms(300, 50, "ramp_up", 50) == 175
    assert pattern_interval_ms(300, 50, "ramp_up", 100) == 50
    assert pattern_interval_ms(300, 50, "ramp_up", 500) == 50
    # Ramp down is the mirror image.
    assert pattern_interval_ms(50, 300, "ramp_down", 0) == 50
    assert pattern_interval_ms(50, 300, "ramp_down", 100) == 300
    # Pulse: 10 clicks at base, 5 clicks at 5x pause, repeating.
    assert pattern_interval_ms(100, None, "pulse", 0) == 100
    assert pattern_interval_ms(100, None, "pulse", 9) == 100
    assert pattern_interval_ms(100, None, "pulse", 10) == 500
    assert pattern_interval_ms(100, None, "pulse", 14) == 500
    assert pattern_interval_ms(100, None, "pulse", 15) == 100
    # Unknown pattern falls back to steady; results always clamped.
    assert pattern_interval_ms(100, 50, "wat", 3) == 100
    assert pattern_interval_ms(99999, 1, "ramp_up", 0) == 5000


def test_clicker_config_modes_and_patterns_sanitized():
    burst = cfg(mode="burst").sanitized()
    assert burst.max_clicks == 10  # default burst count
    timed = cfg(mode="timed").sanitized()
    assert timed.max_duration_ms == 10_000
    assert cfg(mode="nonsense").sanitized().mode == "toggle"
    assert cfg(pattern="nonsense").sanitized().pattern == "steady"
    ramp = cfg(pattern="ramp_up", pattern_end_ms=99999).sanitized()
    assert ramp.pattern_end_ms == 5000


def test_burst_mode_stops_after_count(clicker, mouse):
    clicker.start(cfg(mode="burst", max_clicks=4))
    assert wait_until(lambda: clicker.snapshot().state is ClickerState.STOPPED)
    assert mouse.count == 4


def test_no_catchup_burst_after_lag():
    # interval 50ms; run ~0.3s => at most ~7 clicks, not a burst of dozens
    mouse = FakeMouse()
    c = Clicker(mouse)
    try:
        c.start(cfg())
        time.sleep(0.3)
        c.stop()
        assert mouse.count <= 10
    finally:
        c.shutdown()
