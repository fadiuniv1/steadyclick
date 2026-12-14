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
    from fakes import FakeScreen

    mouse = FakeMouse()
    keyboard = FakeKeyboard()
    runner = MacroRunner(mouse, keyboard, screen=FakeScreen(_find_frame()))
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
    # DelayStep(40) honored (allow Windows timer-quantum slack under load).
    assert snap.elapsed_ms >= 25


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


RED = (255, 0, 0)
BLACK = (0, 0, 0)


def _find_frame():
    from steadyclick.core.pixels import ScreenFrame

    # 3x2 frame at origin (100, 200); RED at local (2, 1)
    pixels = (BLACK, BLACK, BLACK, BLACK, BLACK, RED)
    return ScreenFrame(3, 2, pixels, origin_x=100, origin_y=200)


def test_find_color_step_validation_and_clamping():
    from steadyclick.core.macro import FindColorStep

    with pytest.raises(ValueError):
        FindColorStep(palette=())  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        FindColorStep(on_not_found="explode")  # type: ignore[arg-type]
    step = FindColorStep(
        region=(-5, 10, 0, 999999),
        palette=((300, -1, 12),),
        tolerance=9999,
    )
    assert step.region == (0, 10, 1, 100_000)
    assert step.palette == ((255, 0, 12),)
    assert step.tolerance == 64


def test_find_color_serialization_round_trip():
    from steadyclick.core.macro import FindColorStep, step_from_dict, step_to_dict

    step = FindColorStep(
        button=MouseButton.RIGHT,
        region=(100, 200, 30, 40),
        palette=((255, 0, 0), (0, 255, 0)),
        tolerance=7,
        on_not_found="stop",
    )
    assert step_from_dict(step_to_dict(step)) == step


def test_runner_find_color_clicks_match(rig):
    from steadyclick.core.macro import FindColorStep

    runner, mouse, _ = rig
    runner._screen = _fake_screen(_find_frame())
    step = FindColorStep(
        button=MouseButton.RIGHT, region=(100, 200, 3, 2), palette=(RED,), tolerance=0
    )
    assert runner.start(Macro("find", steps=(step,)))
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert mouse.events == [("move", 102, 201), ("click", MouseButton.RIGHT)]


def test_runner_find_color_skip_and_stop_when_absent(rig):
    from steadyclick.core.macro import FindColorStep

    runner, mouse, _ = rig
    runner._screen = _fake_screen(_find_frame())
    skip_step = FindColorStep(region=(0, 0, 2, 2), palette=((1, 2, 3),))
    assert runner.start(Macro("skip", steps=(skip_step, ClickStep())))
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert mouse.clicks == [MouseButton.LEFT]  # only the plain click ran

    stop_step = FindColorStep(region=(0, 0, 2, 2), palette=((1, 2, 3),), on_not_found="stop")
    assert runner.start(Macro("halt", steps=(stop_step, ClickStep())))
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert runner.snapshot().last_stop_reason is StopReason.PIXEL_NOT_FOUND
    assert mouse.clicks == [MouseButton.LEFT]  # unchanged: halted before click step


def test_runner_find_color_panic_during_capture_never_clicks(rig):
    from steadyclick.core.macro import FindColorStep

    runner, mouse, _ = rig
    screen = _fake_screen(_find_frame(), on_capture=runner.panic_stop)
    runner._screen = screen
    step = FindColorStep(region=(100, 200, 3, 2), palette=(RED,))
    assert runner.start(Macro("panic", steps=(step,)))
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert mouse.clicks == []


def test_runner_find_color_without_screen_fails_safely(rig):
    from steadyclick.core.macro import FindColorStep

    runner, mouse, _ = rig
    runner._screen = None
    step = FindColorStep(region=(0, 0, 2, 2), palette=(RED,))
    assert runner.start(Macro("noscreen", steps=(step,)))
    assert wait_until(lambda: runner.snapshot().state is MacroState.ERROR)
    assert mouse.clicks == []


def test_runner_find_color_match_helpers_do_not_click(rig):
    runner, mouse, _ = rig
    runner._screen = _fake_screen(_find_frame())
    frame = runner.capture_region((100, 200, 3, 2))
    assert frame.width == 3
    match = runner.find_color_match((100, 200, 3, 2), (RED,), 0)
    assert match == (102, 201)
    assert runner.find_color_match((100, 200, 3, 2), ((1, 2, 3),), 0) is None
    assert mouse.clicks == [] and mouse.moves == []


def _fake_screen(frame, on_capture=None):
    from fakes import FakeScreen

    return FakeScreen(frame, on_capture=on_capture)


def test_dry_run_suppresses_all_outputs(rig):
    runner, mouse, keyboard = rig
    macro = Macro(
        "dry",
        steps=(ClickStep(), KeyStep("a"), MoveStep(10, 10), DelayStep(10)),
    )
    assert runner.start(macro, dry_run=True)
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    snap = runner.snapshot()
    assert snap.dry_run is True
    assert snap.steps_done == 4
    assert mouse.clicks == [] and mouse.moves == []
    assert keyboard.taps == []


def test_dry_run_find_color_captures_but_never_clicks(rig):
    from steadyclick.core.macro import FindColorStep

    runner, mouse, _ = rig
    step = FindColorStep(region=(100, 200, 3, 2), palette=(RED,))
    assert runner.start(Macro("dryfind", steps=(step,)), dry_run=True)
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert runner.snapshot().steps_done == 1
    assert mouse.clicks == [] and mouse.moves == []


def test_normal_run_snapshot_is_not_dry(rig):
    runner, _, _ = rig
    assert runner.start(Macro("wet", steps=(ClickStep(),)))
    assert wait_until(lambda: runner.snapshot().steps_done == 1)
    assert runner.snapshot().dry_run is False
    runner.stop()


def test_image_match_step_validation_and_serialization():
    from steadyclick.core.macro import ImageMatchStep, step_from_dict, step_to_dict

    with pytest.raises(ValueError):
        ImageMatchStep(template="")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ImageMatchStep(template="x.png", click_at="middle")  # type: ignore[arg-type]
    step = ImageMatchStep(
        button=MouseButton.RIGHT,
        region=(100, 200, 300, 180),
        template="template-red.png",
        threshold=1.7,
        click_at="custom",
        offset_x=-5,
        offset_y=999999,
        on_not_found="stop",
    )
    assert step.threshold == 1.0  # clamped
    assert step.offset_y == 100_000
    assert step_from_dict(step_to_dict(step)) == step


def _image_rig(frame, template_frame):

    mouse = FakeMouse()
    runner = MacroRunner(
        mouse,
        FakeKeyboard(),
        screen=_fake_screen(frame),
        template_loader=lambda name: template_frame,
    )
    return runner, mouse


def _big_red_frame():
    from steadyclick.core.pixels import ScreenFrame

    pixels = [(0, 0, 0)] * (60 * 36)
    for yy in range(10, 26):
        for xx in range(18, 42):
            pixels[yy * 60 + xx] = (220, 30, 40)
    return ScreenFrame(60, 36, tuple(pixels), origin_x=400, origin_y=300)


def test_runner_image_match_clicks_center():
    from steadyclick.core.macro import ImageMatchStep
    from steadyclick.core.pixels import ScreenFrame

    template = ScreenFrame(24, 16, tuple([(220, 30, 40)] * (24 * 16)))
    runner, mouse = _image_rig(_big_red_frame(), template)
    try:
        step = ImageMatchStep(region=(400, 300, 60, 36), template="t.png", threshold=0.99)
        assert runner.start(Macro("img", steps=(step,)))
        assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
        # Center of the 24x16 match at local (18,10) -> global (430, 318).
        assert mouse.events == [("move", 430, 318), ("click", MouseButton.LEFT)]
    finally:
        runner.shutdown()


def test_runner_image_below_threshold_skips_and_stop_halts():
    from steadyclick.core.macro import ImageMatchStep
    from steadyclick.core.pixels import ScreenFrame

    # Blue template can never match the red frame (fake screen ignores region).
    template = ScreenFrame(24, 16, tuple([(0, 0, 255)] * (24 * 16)))
    runner, mouse = _image_rig(_big_red_frame(), template)
    try:
        picky = ImageMatchStep(
            region=(0, 0, 20, 20), template="t.png", threshold=0.99, on_not_found="skip"
        )
        assert runner.start(Macro("skip", steps=(picky, ClickStep())))
        assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
        assert mouse.clicks == [MouseButton.LEFT]  # only plain click step

        halting = ImageMatchStep(
            region=(0, 0, 20, 20), template="t.png", threshold=0.99, on_not_found="stop"
        )
        assert runner.start(Macro("halt", steps=(halting, ClickStep())))
        assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
        assert runner.snapshot().last_stop_reason is StopReason.TEMPLATE_NOT_FOUND
        assert mouse.clicks == [MouseButton.LEFT]
    finally:
        runner.shutdown()


def test_image_match_step_scale_mode_and_grayscale():
    from steadyclick.core.macro import ImageMatchStep, step_from_dict, step_to_dict

    with pytest.raises(ValueError):
        ImageMatchStep(template="x.png", scale_mode="all")  # type: ignore[arg-type]
    step = ImageMatchStep(template="red.png", scale_mode="multi", grayscale=True, threshold=0.8)
    assert step_from_dict(step_to_dict(step)) == step
    legacy = step_from_dict(
        {
            "type": "image",
            "template": "red.png",
            "region": {"x": 0, "y": 0, "width": 10, "height": 10},
        }
    )
    assert legacy.scale_mode == "single" and legacy.grayscale is False


def test_runner_image_multi_scale_clicks_scaled_center():
    from steadyclick.core.imaging import _resample
    from steadyclick.core.macro import ImageMatchStep
    from steadyclick.core.pixels import ScreenFrame

    red = (220, 30, 40)
    tpix = [red] * (24 * 16)
    for cx, cy in ((0, 0), (23, 0), (0, 15), (23, 15)):
        tpix[cy * 24 + cx] = (255, 255, 255)
    tpix[8 * 24 + 12] = (0, 0, 0)
    template = ScreenFrame(24, 16, tuple(tpix))
    scaled = _resample(template, 36, 24)
    pixels = [(0, 0, 0)] * (60 * 36)
    for yy in range(24):
        for xx in range(36):
            pixels[(8 + yy) * 60 + (10 + xx)] = scaled.pixels[yy * 36 + xx]
    frame = ScreenFrame(60, 36, tuple(pixels), origin_x=400, origin_y=300)
    runner, mouse = _image_rig(frame, template)
    try:
        step = ImageMatchStep(
            region=(400, 300, 60, 36), template="t.png", threshold=0.99, scale_mode="multi"
        )
        assert runner.start(Macro("scaled", steps=(step,)))
        assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
        # 36x24 match at local (10,8): center local (28,20) -> global (428, 320).
        assert mouse.events == [("move", 428, 320), ("click", MouseButton.LEFT)]
    finally:
        runner.shutdown()


def test_runner_image_missing_template_fails_safely():
    from steadyclick.core.macro import ImageMatchStep

    runner, mouse = _image_rig(_big_red_frame(), _big_red_frame())

    def boom(name):
        raise RuntimeError("template file missing")

    runner._template_loader = boom
    try:
        step = ImageMatchStep(region=(400, 300, 60, 36), template="gone.png")
        assert runner.start(Macro("gone", steps=(step,)))
        assert wait_until(lambda: runner.snapshot().state is MacroState.ERROR)
        assert mouse.clicks == []
    finally:
        runner.shutdown()


def test_section_step_round_trip_and_runner_skips():
    from steadyclick.core.macro import SectionStep, step_from_dict, step_to_dict

    step = SectionStep("Login")
    assert step_from_dict(step_to_dict(step)) == step
    assert step_from_dict({"type": "section"}) == SectionStep("Section")
    with pytest.raises(ValueError):
        SectionStep("   ")


def test_runner_skips_sections(rig):
    from steadyclick.core.macro import SectionStep

    runner, mouse, _ = rig
    macro = Macro(
        "chaptered",
        steps=(
            SectionStep("Start"),
            ClickStep(),
            SectionStep("Middle"),
            ClickStep(MouseButton.RIGHT),
            SectionStep("End"),
        ),
    )
    assert runner.start(macro)
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert runner.snapshot().steps_done == 2  # sections not counted as executed
    assert mouse.clicks == [MouseButton.LEFT, MouseButton.RIGHT]


def test_sections_only_macro_refuses_to_start(rig):
    from steadyclick.core.macro import SectionStep

    runner, mouse, _ = rig
    assert runner.start(Macro("empty", steps=(SectionStep("Only"),))) is False
    assert mouse.count == 0


def test_chord_step_round_trip_and_validation():
    from steadyclick.core.macro import ChordStep, step_from_dict, step_to_dict

    step = ChordStep("ctrl+shift+q", hold_ms=250)
    assert step.spec == "Ctrl+Shift+Q"
    assert step_from_dict(step_to_dict(step)) == step
    assert ChordStep("a", hold_ms=999999).hold_ms == 60_000
    assert ChordStep("a", hold_ms=-5).hold_ms == 0
    with pytest.raises(ValueError):
        ChordStep("BananaKey")
    legacy = step_from_dict({"type": "chord", "spec": "Enter"})
    assert legacy.hold_ms == 0


def test_image_step_mask_and_choice_round_trip():
    from steadyclick.core.macro import ImageMatchStep, step_from_dict, step_to_dict

    step = ImageMatchStep(template="t.png", mask_color=(12, 34, 56), match_choice="nearest")
    assert step_from_dict(step_to_dict(step)) == step
    legacy = step_from_dict(
        {"type": "image", "template": "t.png", "region": {"x": 0, "y": 0, "width": 9, "height": 9}}
    )
    assert legacy.mask_color is None and legacy.match_choice == "best"
    with pytest.raises(ValueError):
        ImageMatchStep(template="t.png", match_choice="random")  # type: ignore[arg-type]


def test_runner_image_nearest_of_many():
    from steadyclick.core.macro import ImageMatchStep
    from steadyclick.core.pixels import ScreenFrame

    red = (220, 30, 40)
    template = ScreenFrame(4, 4, tuple([red] * 16))
    pixels = [(0, 0, 0)] * (60 * 36)
    for ox, oy in ((5, 5), (40, 20)):
        for yy in range(oy, oy + 4):
            for xx in range(ox, ox + 4):
                pixels[yy * 60 + xx] = red
    frame = ScreenFrame(60, 36, tuple(pixels), origin_x=400, origin_y=300)
    runner, mouse = _image_rig(frame, template)
    mouse.pos = (445, 322)  # logical, near the second square's center (442, 322)
    try:
        step = ImageMatchStep(
            region=(400, 300, 60, 36), template="t.png", threshold=0.99, match_choice="nearest"
        )
        assert runner.start(Macro("near", steps=(step,)))
        assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
        # Center of nearest square: local (42, 22) -> global (442, 322).
        assert mouse.events == [("move", 442, 322), ("click", MouseButton.LEFT)]
    finally:
        runner.shutdown()


def test_runner_chord_tap_order_and_hold_panic_release(rig):
    from steadyclick.core.macro import ChordStep

    runner, _mouse, keyboard = rig
    assert runner.start(Macro("chord", steps=(ChordStep("Ctrl+Shift+Q"),)))
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert keyboard.events == [("press", "Ctrl+Shift+Q"), ("release", "Ctrl+Shift+Q")]

    assert runner.start(Macro("hold", steps=(ChordStep("Space", hold_ms=5000), ClickStep())))
    import time

    time.sleep(0.15)
    runner.panic_stop()
    assert keyboard.events[-2:] == [("press", "Space"), ("release", "Space")]
    assert runner.snapshot().steps_done == 0
    assert runner.snapshot().last_stop_reason is StopReason.PANIC


def test_runner_chord_dry_run_suppresses(rig):
    from steadyclick.core.macro import ChordStep

    runner, _mouse, keyboard = rig
    assert runner.start(Macro("dry", steps=(ChordStep("Enter", hold_ms=10),)), dry_run=True)
    assert wait_until(lambda: runner.snapshot().state is MacroState.STOPPED)
    assert keyboard.events == []
    assert runner.snapshot().steps_done == 1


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
