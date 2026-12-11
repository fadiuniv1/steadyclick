import time

import pytest

from fakes import FakeKeyboard, FakeMouse, wait_until
from steadyclick.core.macro import (
    ClickStep,
    DelayStep,
    KeyStep,
    Macro,
    MacroRunner,
    MacroState,
    MoveStep,
)
from steadyclick.core.state import MouseButton, StopReason


@pytest.fixture
def rig():
    mouse = FakeMouse()
    keyboard = FakeKeyboard()
    runner = MacroRunner(mouse, keyboard)
    yield runner, mouse, keyboard
    runner.shutdown()


def test_steps_execute_in_order(rig):
    runner, mouse, keyboard = rig
    macro = Macro(
        "demo",
        steps=(
            ClickStep(MouseButton.RIGHT),
            DelayStep(40),
            KeyStep("a"),
            MoveStep(10, 20),
        ),
    )
    assert runner.start(macro)
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    snap = runner.snapshot()
    assert snap.steps_done == 4
    assert mouse.clicks == [MouseButton.RIGHT]
    assert keyboard.taps == ["A"]
    assert mouse.moves == [(10, 20)]
    assert snap.elapsed_ms >= 35


def test_loops_repeat_exactly(rig):
    runner, mouse, _ = rig
    assert runner.start(Macro("loop", steps=(ClickStep(),), loops=3))
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert mouse.count == 3
    assert runner.snapshot().loops_done == 3


def test_empty_macro_refuses_to_start(rig):
    runner, mouse, _ = rig
    assert runner.start(Macro("empty", steps=())) is False
    assert runner.snapshot().state is MacroState.STOPPED
    assert mouse.count == 0


def test_panic_during_delay_halts_before_next_step(rig):
    runner, mouse, keyboard = rig
    assert runner.start(Macro("slow", steps=(DelayStep(5000), ClickStep())))
    time.sleep(0.15)
    started = time.monotonic()
    runner.panic_stop()
    assert time.monotonic() - started < 1.0
    snap = runner.snapshot()
    assert snap.state is MacroState.STOPPED
    assert snap.last_stop_reason is StopReason.PANIC
    assert mouse.count == 0
    assert MouseButton.LEFT in mouse.released
    assert keyboard.released_all >= 1


def test_step_error_stops_safely(rig):
    runner, mouse, keyboard = rig
    keyboard.fail = True
    assert runner.start(Macro("boom", steps=(KeyStep("b"), ClickStep())))
    assert wait_until(lambda: runner.snapshot().state is MacroState.ERROR)
    assert "synthetic" in (runner.snapshot().last_error or "")
    time.sleep(0.1)
    assert mouse.count == 0  # click step never ran


def test_start_while_running_is_noop(rig):
    runner, mouse, _ = rig
    macro = Macro("x", steps=(DelayStep(300), ClickStep()), loops=1)
    assert runner.start(macro)
    assert runner.start(macro) is False
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert mouse.count == 1


def test_shutdown_is_final_and_idempotent(rig):
    runner, mouse, _ = rig
    runner.start(Macro("x", steps=(DelayStep(5000), ClickStep())))
    time.sleep(0.1)
    runner.shutdown()
    runner.shutdown()
    assert runner.start(Macro("y", steps=(ClickStep(),))) is False
    assert runner.snapshot().state is MacroState.STOPPED


def test_clamping():
    assert Macro("m", steps=(ClickStep(),), loops=0).loops == 1
    assert Macro("m", steps=(ClickStep(),), loops=10**9).loops == 1000
    assert DelayStep(-50).ms == 0
    assert DelayStep(10**9).ms == 60_000
    assert MoveStep(-3, 10**9).x == 0
    assert MoveStep(-3, 10**9).y == 100_000
    assert KeyStep("ctrl+shift+q").spec == "Ctrl+Shift+Q"


def test_invalid_key_step_rejected():
    with pytest.raises(ValueError):
        KeyStep("BananaKey")


def test_step_serialization_round_trip():
    from steadyclick.core.macro import step_from_dict, step_to_dict

    steps = [
        ClickStep(MouseButton.RIGHT),
        KeyStep("ctrl+shift+q"),
        DelayStep(250),
        MoveStep(320, 200),
    ]
    for step in steps:
        assert step_from_dict(step_to_dict(step)) == step


def test_macro_serialization_round_trip():
    macro = Macro(
        "greeting",
        steps=(ClickStep(), DelayStep(10), KeyStep("enter")),
        loops=4,
    )
    restored = Macro.from_dict(macro.to_dict())
    assert restored == macro


def test_macro_from_dict_clamps_numbers():
    macro = Macro.from_dict(
        {
            "name": "x",
            "loops": 99999,
            "steps": [{"type": "delay", "ms": 999999}, {"type": "move", "x": -5, "y": 999999}],
        }
    )
    assert macro.loops == 1000
    assert macro.steps[0].ms == 60_000
    assert (macro.steps[1].x, macro.steps[1].y) == (0, 100_000)


def test_fixed_click_step_round_trip_and_describe():
    from steadyclick.core.macro import step_from_dict, step_to_dict

    step = ClickStep(MouseButton.RIGHT, x=120, y=340)
    assert step_from_dict(step_to_dict(step)) == step
    assert "120" in step.describe() and "340" in step.describe()
    # Old format without coords loads as a current-position click.
    legacy = step_from_dict({"type": "click", "button": "left"})
    assert legacy == ClickStep(MouseButton.LEFT)
    assert legacy.x is None and legacy.y is None


def test_fixed_click_validation_and_clamping():
    with pytest.raises(ValueError):
        ClickStep(x=10)  # y missing
    with pytest.raises(ValueError):
        ClickStep(y=10)  # x missing
    step = ClickStep(x=-5, y=10**9)
    assert (step.x, step.y) == (0, 100_000)


def test_runner_moves_before_fixed_click(rig):
    runner, mouse, _ = rig
    macro = Macro("fixed", steps=(ClickStep(MouseButton.RIGHT, x=10, y=20),), loops=2)
    assert runner.start(macro)
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert mouse.events == [
        ("move", 10, 20),
        ("click", MouseButton.RIGHT),
        ("move", 10, 20),
        ("click", MouseButton.RIGHT),
    ]


def test_runner_current_position_click_does_not_move(rig):
    runner, mouse, _ = rig
    assert runner.start(Macro("here", steps=(ClickStep(),)))
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert mouse.moves == []
    assert mouse.clicks == [MouseButton.LEFT]


def test_macro_from_dict_rejects_garbage():
    from steadyclick.core.macro import step_from_dict

    with pytest.raises(ValueError):
        Macro.from_dict({"steps": [{"type": "explode"}]})
    with pytest.raises(ValueError):
        step_from_dict({"type": "key", "spec": "BananaKey"})
    with pytest.raises(ValueError):
        step_from_dict("not-a-dict")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Macro.from_dict("nope")  # type: ignore[arg-type]
