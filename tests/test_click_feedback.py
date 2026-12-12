from steadyclick.ui.click_feedback import ClickPulse


def test_pulse_shows_then_fades(qtbot):
    pulse = ClickPulse()
    qtbot.addWidget(pulse)
    pulse.configure(enabled=True, reduce_motion=False)
    pulse.show_pulse(120, 90)
    assert pulse.isVisible() is True
    qtbot.waitUntil(lambda: not pulse.isVisible(), timeout=3000)


def test_pulse_noop_when_disabled(qtbot):
    pulse = ClickPulse()
    qtbot.addWidget(pulse)
    pulse.configure(enabled=False, reduce_motion=False)
    pulse.show_pulse(120, 90)
    assert pulse.isVisible() is False


def test_pulse_noop_when_reduced_motion(qtbot):
    pulse = ClickPulse()
    qtbot.addWidget(pulse)
    pulse.configure(enabled=True, reduce_motion=True)
    pulse.show_pulse(120, 90)
    assert pulse.isVisible() is False
