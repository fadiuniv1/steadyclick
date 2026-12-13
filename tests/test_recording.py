from steadyclick.core.macro import ClickStep, DelayStep, KeyStep, MoveStep
from steadyclick.core.recording import KeyEvent, MouseEvent, convert_events
from steadyclick.core.state import MouseButton as Btn


def test_simple_click_becomes_fixed_click():
    events = [
        MouseEvent("press", 100, 100, Btn.LEFT, 1000),
        MouseEvent("release", 101, 100, Btn.LEFT, 1080),
    ]
    result = convert_events(events)
    assert result.steps == (ClickStep(Btn.LEFT, x=100, y=100),)
    assert result.skipped_char_events == 0


def test_gap_becomes_quantized_delay():
    events = [
        MouseEvent("press", 10, 10, Btn.LEFT, 1000),
        MouseEvent("release", 10, 10, Btn.LEFT, 1010),
        MouseEvent("press", 20, 20, Btn.RIGHT, 2003),
        MouseEvent("release", 20, 20, Btn.RIGHT, 2010),
    ]
    result = convert_events(events)
    # Release(1010) -> press(2003) gap is 993ms, quantized down to 990.
    assert result.steps == (
        ClickStep(Btn.LEFT, x=10, y=10),
        DelayStep(990),
        ClickStep(Btn.RIGHT, x=20, y=20),
    )


def test_drag_becomes_move_delay_click_at_end():
    events = [
        MouseEvent("press", 100, 100, Btn.LEFT, 0),
        MouseEvent("move", 150, 120, None, 100),
        MouseEvent("release", 160, 120, Btn.LEFT, 200),
    ]
    result = convert_events(events)
    assert result.steps == (
        MoveStep(100, 100),
        DelayStep(200),
        ClickStep(Btn.LEFT, x=160, y=120),
    )
    assert result.dropped_events == 1  # the intermediate move


def test_character_keys_dropped_special_keys_kept():
    events = [
        KeyEvent("press", "a", 0, printable=True),
        KeyEvent("press", "Enter", 100, printable=False),
        KeyEvent("release", "a", 120, printable=True),
        KeyEvent("press", "b", 200, printable=True),
        KeyEvent("press", "F5", 300, printable=False),
    ]
    result = convert_events(events)
    # Enter at 100ms, then a 200ms gap before F5 becomes a DelayStep.
    assert result.steps == (KeyStep("Enter"), DelayStep(200), KeyStep("F5"))
    assert result.skipped_char_events == 2


def test_moves_and_wheel_dropped():
    events = [
        MouseEvent("move", 10, 10, None, 0),
        MouseEvent("wheel", 10, 10, None, 50),
        MouseEvent("press", 30, 30, Btn.LEFT, 100),
        MouseEvent("release", 30, 30, Btn.LEFT, 120),
    ]
    result = convert_events(events)
    assert result.steps == (ClickStep(Btn.LEFT, x=30, y=30),)
    assert result.dropped_events == 2


def test_empty_and_release_only_produce_no_steps():
    assert convert_events([]).steps == ()
    only_release = [MouseEvent("release", 5, 5, Btn.LEFT, 10)]
    assert convert_events(only_release).steps == ()


def test_max_steps_cap():
    events = []
    t = 0
    for i in range(20):
        events.append(MouseEvent("press", i, i, Btn.LEFT, t))
        events.append(MouseEvent("release", i, i, Btn.LEFT, t + 5))
        t += 100
    result = convert_events(events, max_steps=5)
    assert len(result.steps) <= 5
