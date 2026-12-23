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
        made.setdefault("listeners", []).append(listener)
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
    assert set(listener.spec) == {
        "<f6>",
        "<f12>",
        "<f7>",
        "<f8>",
        "<f9>",
        "<f10>",
        "<f11>",
        "<ctrl>+<shift>+q",
    }
    callbacks = controller._hotkey_callbacks()
    assert {"macro_run", "macro_stop"} <= set(callbacks)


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


def test_macro_hotkeys_run_and_stop_current_macro(rig, qtbot):
    controller, mouse, listener = rig
    from steadyclick.core.macro import ClickStep, DelayStep

    controller.window._set_macro_steps([DelayStep(5000), ClickStep()])
    listener.callbacks["<f10>"]()
    qtbot.waitUntil(lambda: controller.macro_runner.snapshot().is_running, timeout=3000)
    thread = controller.macro_runner._thread
    listener.callbacks["<f10>"]()  # running: must not restart
    assert controller.macro_runner._thread is thread
    listener.callbacks["<f11>"]()
    assert wait_until(lambda: controller.macro_runner.snapshot().state.value == "stopped")
    assert mouse.count == 0


def test_macro_stop_hotkey_while_idle_is_noop(rig):
    controller, _mouse, listener = rig
    controller.window.macro_status_label.setText("keep me")
    before = controller.macro_runner.snapshot()
    listener.callbacks["<f11>"]()
    after = controller.macro_runner.snapshot()
    assert after.last_stop_reason is before.last_stop_reason
    assert after.elapsed_ms == before.elapsed_ms
    assert controller.window.macro_status_label.text() == "keep me"


def test_macro_run_hotkey_empty_macro_reports_status(rig):
    controller, _mouse, listener = rig
    controller.window._set_macro_steps(())
    controller.window.macro_status_label.setText("")
    listener.callbacks["<f10>"]()
    assert not controller.macro_runner.snapshot().is_running
    assert controller.window.macro_status_label.text() != ""


def test_macro_hotkey_callback_marshals_onto_gui_thread(rig, qtbot):
    import threading

    controller, mouse, listener = rig
    from steadyclick.core.macro import ClickStep, DelayStep

    controller.window._set_macro_steps([DelayStep(5000), ClickStep()])
    seen = {}

    def worker():
        listener.callbacks["<f10>"]()
        seen["immediate"] = controller.macro_runner.snapshot().is_running
        seen["thread"] = threading.current_thread().ident

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(timeout=3)
    assert not thread.is_alive()
    assert seen["thread"] != threading.main_thread().ident
    assert seen["immediate"] is False
    qtbot.waitUntil(lambda: controller.macro_runner.snapshot().is_running, timeout=3000)
    controller.window.request_macro_stop()
    assert wait_until(lambda: controller.macro_runner.snapshot().state.value == "stopped")


def _patch_settings_dialog(monkeypatch, new_bindings):
    from PySide6.QtWidgets import QDialog

    class FakeSettingsDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, bindings, theme, close_to_tray, parent=None, **kwargs):
            self._new_bindings = new_bindings

        def exec(self):
            return self.DialogCode.Accepted

        def bindings(self):
            return self._new_bindings

        def theme(self):
            return "system"

        def close_to_tray(self):
            return False

        def text_scale_percent(self):
            return 100

        def density(self):
            return "comfortable"

        def font_family(self):
            return "atkinson"

        def click_feedback(self):
            return True

        def reduce_motion(self):
            return False

    monkeypatch.setattr("steadyclick.app.SettingsDialog", FakeSettingsDialog)


def test_open_settings_rebinds_hold_hotkey_when_toggle_changes(rig, monkeypatch):
    from types import SimpleNamespace

    from steadyclick.core.hotkeys import HotkeyBindings

    controller, mouse, _listener = rig
    new_bindings = HotkeyBindings(toggle="F2")
    _patch_settings_dialog(monkeypatch, new_bindings)
    old_hold = controller.hold_hotkey._listener
    controller.open_settings()
    assert controller.config.hotkeys == new_bindings
    assert controller.hold_hotkey.spec == "F2"
    assert old_hold.stopped
    new_hold = controller.hold_hotkey._listener
    assert new_hold is not old_hold and new_hold.started
    assert controller.window._base_config.hotkeys == new_bindings

    controller.window.click_mode_combo.setCurrentIndex(
        controller.window.click_mode_combo.findData("hold")
    )
    f2 = SimpleNamespace(name="f2", char=None)
    new_hold.on_press(f2)
    assert wait_until(lambda: mouse.count >= 2)
    new_hold.on_release(f2)
    assert wait_until(lambda: controller.clicker.snapshot().state.value == "stopped")


def test_open_settings_rolls_back_when_hold_rebind_fails(rig, monkeypatch):
    from steadyclick.core.hotkeys import HotkeyBindings

    controller, _mouse, _listener = rig
    original = controller.config.hotkeys
    new_bindings = HotkeyBindings(toggle="F2", macro_run="F4", macro_stop="F5")
    _patch_settings_dialog(monkeypatch, new_bindings)

    class FailingHoldListener:
        def __init__(self):
            self.started = False
            self.stopped = False

        def start(self):
            if controller.hold_hotkey.spec == "F2":
                raise RuntimeError("F2 is reserved")
            self.started = True

        def stop(self):
            self.stopped = True

    controller.hold_hotkey._factory = lambda _p, _r: FailingHoldListener()
    old_hold = controller.hold_hotkey._listener
    controller.open_settings()
    assert controller.hold_hotkey.spec == "F6"
    assert old_hold.stopped
    restored = controller.hold_hotkey._listener
    assert restored is not old_hold and restored.started
    assert controller.hotkeys.bindings == original
    assert controller.config.hotkeys == original
    assert controller.window._base_config.hotkeys == original
    assert set(controller._test_made["listener"].spec) == set(original.to_pynput_spec())
    assert "could not be registered" in controller.window.error_label.text()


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
