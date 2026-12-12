"""End-to-end wiring test with fake mouse + fake hotkey listener."""

import pytest

from fakes import FakeMouse, wait_until
from steadyclick.app import SteadyClickApp
from steadyclick.core.config import AppConfig, load_config
from steadyclick.main import build_parser


class FakeListener:
    def __init__(self, spec, callbacks):
        self.spec = spec
        # Mirror HotkeyManager's real factory translation.
        self.callbacks = {k: callbacks[v] for k, v in spec.items()}
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


class FakeHoldListener:
    def __init__(self, on_press, on_release):
        self.on_press = on_press
        self.on_release = on_release
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


@pytest.fixture
def rig(qapp, qtbot, tmp_path):
    mouse = FakeMouse()
    made = {}

    def factory(spec, callbacks):
        listener = FakeListener(spec, callbacks)
        made["listener"] = listener
        return listener

    def hold_factory(on_press, on_release):
        listener = FakeHoldListener(on_press, on_release)
        made["hold"] = listener
        return listener

    controller = SteadyClickApp(
        qapp,
        AppConfig(interval_ms=50, max_clicks=None, max_duration_ms=None),
        config_path=tmp_path / "config.toml",
        mouse=mouse,
        hotkey_factory=factory,
        hold_factory=hold_factory,
    )
    controller._test_made = made
    controller.window.show()
    yield controller, mouse, made["listener"]
    controller.shutdown()
    controller.window.close()


def test_app_starts_stopped_with_hotkeys_registered(rig):
    controller, mouse, listener = rig
    assert listener.started
    assert mouse.count == 0
    assert controller.clicker.snapshot().state.value == "stopped"
    assert set(listener.spec) == {"<f6>", "<f12>", "<f7>", "<f8>", "<f9>", "<ctrl>+<shift>+q"}


def test_f6_toggles_and_f12_panics(rig, qtbot):
    controller, mouse, listener = rig
    listener.callbacks["<f6>"]()  # start
    assert wait_until(lambda: mouse.count >= 3)
    qtbot.waitUntil(
        lambda: controller.window.start_stop_button.text() == "Stop clicking", timeout=3000
    )
    listener.callbacks["<f12>"]()  # panic stop
    assert wait_until(lambda: controller.clicker.snapshot().state.value == "stopped")
    assert controller.clicker.snapshot().last_stop_reason.value == "panic"
    qtbot.waitUntil(
        lambda: controller.window.start_stop_button.text() == "Start clicking", timeout=3000
    )


def test_f7_f8_f9_adjust_speed_without_starting(rig):
    controller, mouse, listener = rig
    listener.callbacks["<f7>"]()  # slower: 50 -> 60
    assert controller.clicker.snapshot().interval_ms == 60
    listener.callbacks["<f8>"]()  # faster: 60 -> 50 (clamped minimum)
    assert controller.clicker.snapshot().interval_ms == 50
    listener.callbacks["<f8>"]()
    assert controller.clicker.snapshot().interval_ms == 50
    listener.callbacks["<f9>"]()
    assert controller.clicker.snapshot().interval_ms == 100
    assert mouse.count == 0
    assert controller.clicker.snapshot().state.value == "stopped"


def test_shutdown_unregisters_and_saves(rig, tmp_path):
    controller, mouse, listener = rig
    controller.window.interval_spin.setValue(250)
    controller.shutdown()
    assert listener.stopped
    from steadyclick.core.clicker import ClickerConfig

    assert controller.clicker.start(ClickerConfig()) is False  # shutdown is final
    saved, err = load_config(tmp_path / "config.toml")
    assert err is None
    assert saved.interval_ms == 250


def test_f12_panic_stops_macro_too(rig):
    controller, mouse, listener = rig
    from steadyclick.core.macro import ClickStep, DelayStep, Macro

    macro = Macro("slow", steps=(DelayStep(5000), ClickStep()))
    assert controller.macro_runner.start(macro)
    import time

    time.sleep(0.15)
    listener.callbacks["<f12>"]()
    assert wait_until(lambda: controller.macro_runner.snapshot().state.value == "stopped")
    assert mouse.count == 0


def test_hold_mode_press_starts_release_stops(rig):
    controller, mouse, _listener = rig
    hold_listener = controller._test_made["hold"]
    assert hold_listener.started
    # Switch the window to hold mode (as the Mode combo would).
    controller.window.click_mode_combo.setCurrentIndex(
        controller.window.click_mode_combo.findData("hold")
    )
    from types import SimpleNamespace

    f6 = SimpleNamespace(name="f6", char=None)
    hold_listener.on_press(f6)
    assert wait_until(lambda: mouse.count >= 2)
    hold_listener.on_release(f6)
    assert wait_until(lambda: controller.clicker.snapshot().state.value == "stopped")
    n = mouse.count
    import time

    time.sleep(0.15)
    assert mouse.count == n


def test_cli_parser_defaults_and_bounds():
    args = build_parser().parse_args([])
    assert args.cli is False
    assert args.interval == 100
    assert args.button == "left"
    args = build_parser().parse_args(
        ["--cli", "--interval", "1", "--button", "right", "--max-clicks", "0"]
    )
    assert args.cli is True
    assert args.button == "right"
    # 0 max-clicks means "no limit" in CLI terms; interval clamping happens
    # in ClickerConfig.sanitized(), exercised by the core tests.
    assert args.max_clicks == 0
