import pytest
from PySide6.QtCore import Qt

from fakes import FakeMouse, wait_until
from steadyclick.core.clicker import Clicker
from steadyclick.core.config import AppConfig
from steadyclick.core.state import MouseButton
from steadyclick.ui.main_window import MainWindow


@pytest.fixture
def rig(qtbot):
    mouse = FakeMouse()
    clicker = Clicker(mouse)
    window = MainWindow(AppConfig(), clicker)
    qtbot.addWidget(window)
    window.show()
    yield mouse, clicker, window
    clicker.shutdown()
    window.close()


def test_initial_state_is_stopped(rig):
    mouse, clicker, window = rig
    assert window.start_stop_button.text() == "Start clicking"
    assert window.status_pill.text() == "Stopped"
    assert mouse.count == 0
    assert window.panic_button.isEnabled()


def test_start_button_starts_and_stop_button_stops(rig, qtbot):
    mouse, clicker, window = rig
    window.interval_spin.setValue(50)
    qtbot.mouseClick(
        window.start_stop_button,
        Qt.MouseButton.LeftButton,
        pos=window.start_stop_button.rect().center(),
    )
    assert wait_until(lambda: mouse.count >= 3)
    # Snapshot rendering updates the primary action label. qtbot.waitUntil
    # pumps the Qt event loop (plain time.sleep would starve GUI timers).
    qtbot.waitUntil(lambda: window.start_stop_button.text() == "Stop clicking", timeout=3000)
    qtbot.mouseClick(
        window.start_stop_button,
        Qt.MouseButton.LeftButton,
        pos=window.start_stop_button.rect().center(),
    )
    qtbot.waitUntil(lambda: clicker.snapshot().state.value == "stopped", timeout=3000)
    n = mouse.count
    import time

    time.sleep(0.15)
    assert mouse.count == n


def test_panic_button_stops(rig, qtbot):
    mouse, clicker, window = rig
    window.interval_spin.setValue(50)
    window.start_stop_button.click()
    assert wait_until(lambda: mouse.count >= 2)
    window.panic_button.click()
    assert wait_until(lambda: clicker.snapshot().state.value == "stopped")
    assert MouseButton.LEFT in mouse.released


def test_interval_controls_sync_and_clamp(rig):
    mouse, clicker, window = rig
    window.interval_slider.setValue(250)
    assert window.interval_spin.value() == 250
    assert "4 clicks/sec" in window.cps_label.text()
    window.interval_spin.setValue(100)
    assert window.interval_slider.value() == 100
    assert "10 clicks/sec" in window.cps_label.text()
    window.interval_plus.click()
    assert window.interval_spin.value() == 90
    window.interval_minus.click()
    assert window.interval_spin.value() == 100


def test_preset_buttons(rig):
    _, _, window = rig
    window.preset_500.click()
    assert window.interval_spin.value() == 500
    window.preset_50.click()
    assert window.interval_spin.value() == 50


def test_button_radios_apply_to_clicker(rig):
    mouse, clicker, window = rig
    window.button_right.setChecked(True)
    assert window.config_from_widgets().button is MouseButton.RIGHT
    window.interval_spin.setValue(50)
    window.start_stop_button.click()
    assert wait_until(lambda: mouse.count >= 2)
    assert all(b is MouseButton.RIGHT for b in mouse.clicks)
    window.panic_button.click()


def test_limits_round_trip_widgets(rig):
    _, _, window = rig
    window.duration_check.setChecked(True)
    window.duration_spin.setValue(30)
    window.clicks_check.setChecked(True)
    window.clicks_spin.setValue(42)
    window.focus_check.setChecked(True)
    window.jitter_spin.setValue(5)
    cfg = window.config_from_widgets()
    assert cfg.max_duration_ms == 30_000
    assert cfg.max_clicks == 42
    assert cfg.stop_when_unfocused is True
    assert cfg.jitter_ms == 5

    window.duration_check.setChecked(False)
    window.clicks_check.setChecked(False)
    cfg = window.config_from_widgets()
    assert cfg.max_duration_ms is None
    assert cfg.max_clicks is None


def test_set_config_populates_widgets(rig):
    _, _, window = rig
    window.set_config(
        AppConfig(
            interval_ms=333,
            button=MouseButton.MIDDLE,
            max_clicks=7,
            max_duration_ms=5_000,
            jitter_ms=9,
        )
    )
    assert window.interval_spin.value() == 333
    assert window.button_middle.isChecked()
    assert window.clicks_spin.value() == 7
    assert window.duration_spin.value() == 5
    assert window.jitter_spin.value() == 9


def test_hotkey_summary_matches_bindings(rig):
    _, _, window = rig
    text = window.hotkey_summary.text()
    assert "F6" in text and "F12" in text and "Ctrl+Shift+Q" in text


def test_keyboard_accessible_names(rig):
    _, _, window = rig
    for widget in (
        window.start_stop_button,
        window.panic_button,
        window.interval_spin,
        window.settings_button,
    ):
        assert widget.objectName()  # stable ids for automation / screen readers


def test_close_to_tray_hides_instead_of_closing(rig, qtbot):
    _, _, window = rig
    window.close_to_tray_enabled = True
    window.close()
    assert not window.isVisible()
