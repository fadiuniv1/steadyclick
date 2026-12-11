import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from fakes import FakeMouse, wait_until
from steadyclick.core.clicker import Clicker
from steadyclick.core.config import AppConfig
from steadyclick.core.state import MouseButton
from steadyclick.ui.main_window import MainWindow


@pytest.fixture
def rig(qtbot, tmp_path):
    mouse = FakeMouse()
    clicker = Clicker(mouse)
    from fakes import FakeKeyboard
    from steadyclick.core.macro import MacroRunner
    from steadyclick.core.profiles import MacroStore

    runner = MacroRunner(mouse, FakeKeyboard())
    store = MacroStore(tmp_path / "macros.json")
    window = MainWindow(AppConfig(), clicker, macro_runner=runner, macro_store=store)
    qtbot.addWidget(window)
    window.show()
    yield mouse, clicker, window
    runner.shutdown()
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


def test_window_is_compact(rig, qtbot):
    _, _, window = rig
    assert window.minimumSize().width() <= 520
    assert window.minimumSize().height() <= 480
    assert window.height() <= 680
    assert window.width() <= 640


def test_advanced_collapsed_by_default(rig, qtbot):
    _, _, window = rig
    QApplication.instance().processEvents()
    assert window.advanced_section.is_expanded() is False
    assert window.jitter_spin.isVisible() is False
    assert window.focus_check.isVisible() is False


def test_expanding_advanced_shows_advanced_controls(rig, qtbot):
    _, _, window = rig
    window.resize(600, 660)
    window.advanced_section.set_expanded(True)
    QApplication.instance().processEvents()
    assert window.jitter_spin.isVisible() is True
    assert window.focus_check.isVisible() is True


def test_basic_controls_present_at_minimum_size(rig, qtbot):
    _, _, window = rig
    window.resize(520, 480)
    QApplication.instance().processEvents()
    assert window.start_stop_button.isVisible() is True
    assert window.interval_spin.isVisible() is True
    assert window.panic_button.isVisible() is True
    # Scroll area exists so nothing is clipped away at small sizes.
    assert window.scroll_area is not None


def test_macro_panel_add_remove_clear(rig, qtbot):
    _, _, window = rig
    window.advanced_section.set_expanded(True)
    assert window.macro_steps() == ()
    window.macro_add_click.click()
    assert len(window.macro_steps()) == 1
    window.macro_delay_spin.setValue(250)
    window.macro_add_delay.click()
    steps = window.macro_steps()
    assert len(steps) == 2
    assert steps[1].ms == 250
    window.macro_step_list.setCurrentRow(0)
    window.macro_remove_step.click()
    assert len(window.macro_steps()) == 1
    window.macro_clear.click()
    assert window.macro_steps() == ()


def test_macro_run_with_no_steps_does_not_start(rig, qtbot):
    mouse, clicker, window = rig
    window.advanced_section.set_expanded(True)
    window.macro_run_button.click()
    QApplication.instance().processEvents()
    assert mouse.count == 0
    assert window.macro_status_label.text() != ""


def test_macro_run_executes_steps(rig, qtbot):
    mouse, clicker, window = rig
    window.interval_spin.setValue(50)
    window.advanced_section.set_expanded(True)
    window.macro_add_click.click()
    window.macro_loops_spin.setValue(2)
    window.macro_run_button.click()
    assert wait_until(lambda: mouse.count >= 2)
    assert wait_until(lambda: window.macro_runner.snapshot().state.value == "stopped")


def _add_click_and_delay(window, delay_ms=250):
    window.macro_add_click.click()
    window.macro_delay_spin.setValue(delay_ms)
    window.macro_add_delay.click()


def test_macro_move_step_up_down(rig, qtbot):
    _, _, window = rig
    from steadyclick.core.macro import ClickStep, DelayStep

    window.advanced_section.set_expanded(True)
    _add_click_and_delay(window)
    # Move the delay step (row 1) up.
    window.macro_step_list.setCurrentRow(1)
    window.macro_move_up.click()
    steps = window.macro_steps()
    assert isinstance(steps[0], DelayStep) and isinstance(steps[1], ClickStep)
    assert window.macro_step_list.currentRow() == 0  # selection follows the step
    # Moving up at the top is a no-op.
    window.macro_move_up.click()
    assert window.macro_steps() == steps
    # Move it back down.
    window.macro_move_down.click()
    assert isinstance(window.macro_steps()[0], ClickStep)
    assert window.macro_step_list.currentRow() == 1


def test_macro_edit_delay_in_place(rig, qtbot):
    mouse, clicker, window = rig
    from steadyclick.core.macro import ClickStep, DelayStep

    window.advanced_section.set_expanded(True)
    _add_click_and_delay(window, delay_ms=250)
    window.macro_step_list.setCurrentRow(1)
    QApplication.instance().processEvents()
    assert window.macro_edit_delay_spin.value() == 250
    assert window.macro_apply_edit.isEnabled()
    window.macro_edit_delay_spin.setValue(750)
    window.macro_apply_edit.click()
    steps = window.macro_steps()
    assert isinstance(steps[0], ClickStep)
    assert steps[1] == DelayStep(750)
    assert mouse.count == 0  # editing never runs anything


def test_macro_edit_click_button_in_place(rig, qtbot):
    _, _, window = rig
    from steadyclick.core.macro import ClickStep

    window.advanced_section.set_expanded(True)
    window.button_left.setChecked(True)
    window.macro_add_click.click()
    window.macro_step_list.setCurrentRow(0)
    window.button_right.setChecked(True)
    assert window.macro_apply_edit.isEnabled()
    window.macro_apply_edit.click()
    assert window.macro_steps()[0] == ClickStep(MouseButton.RIGHT)


def test_macro_apply_edit_disabled_without_selection(rig, qtbot):
    _, _, window = rig
    window.advanced_section.set_expanded(True)
    assert window.macro_apply_edit.isEnabled() is False
    window.macro_apply_edit.click()  # harmless no-op
    assert window.macro_steps() == ()


def test_macro_profile_save_and_load(rig, qtbot, tmp_path):
    mouse, clicker, window = rig
    from steadyclick.core.profiles import MacroStore

    window.advanced_section.set_expanded(True)
    _add_click_and_delay(window, delay_ms=300)
    window.macro_loops_spin.setValue(3)
    window.macro_name_edit.setText("greeting")
    window.macro_save_button.click()
    assert "greeting" in window.macro_store.list_names()

    # Fresh panel over the same store loads it back without running.
    window.macro_clear.click()
    window.macro_loops_spin.setValue(1)
    index = window.macro_profile_combo.findText("greeting")
    assert index >= 0
    window.macro_profile_combo.setCurrentIndex(index)
    window.macro_load_button.click()
    assert len(window.macro_steps()) == 2
    assert window.macro_loops_spin.value() == 3
    assert window.macro_name_edit.text() == "greeting"
    assert mouse.count == 0

    # Persisted on disk via a brand-new store instance.
    assert MacroStore(tmp_path / "macros.json").get("greeting").loops == 3


def test_macro_profile_overwrite_and_delete(rig, qtbot):
    _, _, window = rig
    window.advanced_section.set_expanded(True)
    window.macro_add_click.click()
    window.macro_name_edit.setText("demo")
    window.macro_save_button.click()
    window.macro_loops_spin.setValue(7)
    window.macro_save_button.click()  # overwrite same name
    assert window.macro_store.list_names() == ["demo"]
    assert window.macro_store.get("demo").loops == 7

    window.macro_profile_combo.setCurrentText("demo")
    window.macro_delete_button.click()
    assert window.macro_store.list_names() == []
    assert window.macro_profile_combo.findText("demo") < 0


def test_macro_add_fixed_click_uses_spins_and_radio(rig, qtbot):
    mouse, _, window = rig
    from steadyclick.core.macro import ClickStep

    window.advanced_section.set_expanded(True)
    window.button_right.setChecked(True)
    window.macro_x_spin.setValue(120)
    window.macro_y_spin.setValue(340)
    window.macro_add_fixed_click.click()
    assert window.macro_steps() == (ClickStep(MouseButton.RIGHT, x=120, y=340),)
    assert mouse.count == 0  # adding never clicks


def test_macro_from_cursor_fills_spins_without_clicking(rig, qtbot):
    mouse, _, window = rig
    window.advanced_section.set_expanded(True)
    mouse.pos = (55, 66)
    window.macro_cursor_button.click()
    assert window.macro_x_spin.value() == 55
    assert window.macro_y_spin.value() == 66
    assert mouse.count == 0
    assert window.macro_steps() == ()


def test_macro_list_supports_drag_reorder(rig, qtbot):
    from PySide6.QtWidgets import QAbstractItemView

    _, _, window = rig
    from steadyclick.core.macro import ClickStep, DelayStep

    window.advanced_section.set_expanded(True)
    window.button_left.setChecked(True)
    window.macro_add_click.click()
    window.macro_add_delay.click()
    window.button_right.setChecked(True)
    window.macro_add_click.click()
    assert window.macro_step_list.dragDropMode() == QAbstractItemView.DragDropMode.InternalMove

    # Simulate a drag: move the first visible row to the end, then sync.
    item = window.macro_step_list.takeItem(0)
    window.macro_step_list.insertItem(2, item)
    window._macro_sync_from_list()
    assert window.macro_steps() == (
        DelayStep(250),
        ClickStep(MouseButton.RIGHT),
        ClickStep(MouseButton.LEFT),
    )


def _red_frame():
    from steadyclick.core.pixels import ScreenFrame

    black = (0, 0, 0)
    red = (255, 0, 0)
    return ScreenFrame(3, 2, (black, black, black, black, black, red), origin_x=100, origin_y=200)


def _capture_palette_via_stubbed_picker(window):
    from fakes import FakeScreen

    window.macro_runner._screen = FakeScreen(_red_frame())
    window._pick_region = lambda: (0, 0, 3, 2)
    window.macro_pick_object.click()


def test_find_color_capture_add_and_test_scan(rig, qtbot):
    from steadyclick.core.macro import FindColorStep

    mouse, _, window = rig
    window.advanced_section.set_expanded(True)
    _capture_palette_via_stubbed_picker(window)
    assert (255, 0, 0) in [tuple(c) for c in window._find_palette]
    assert mouse.count == 0  # capturing never clicks
    # Palette also captured the black background; remove it like a user would
    # (swatch removal), so the scan below targets the red object pixel.
    black_index = window._find_palette.index((0, 0, 0))
    window._macro_remove_palette_color(black_index)

    window.macro_find_x_spin.setValue(100)
    window.macro_find_y_spin.setValue(200)
    window.macro_find_w_spin.setValue(3)
    window.macro_find_h_spin.setValue(2)
    window.macro_add_find_click.click()
    steps = window.macro_steps()
    assert len(steps) == 1 and isinstance(steps[0], FindColorStep)
    assert steps[0].region == (100, 200, 3, 2)
    assert (255, 0, 0) in steps[0].palette

    window.macro_test_scan.click()
    text = window.macro_status_label.text()
    assert "102" in text and "201" in text
    assert mouse.count == 0  # test scan never clicks


def test_find_color_add_without_palette_rejected(rig, qtbot):
    mouse, _, window = rig
    window.advanced_section.set_expanded(True)
    window.macro_add_find_click.click()
    assert window.macro_steps() == ()
    assert window.macro_status_label.text() != ""
    assert mouse.count == 0


def test_find_color_edit_round_trip(rig, qtbot):
    _, _, window = rig
    window.advanced_section.set_expanded(True)
    _capture_palette_via_stubbed_picker(window)
    window.macro_find_x_spin.setValue(100)
    window.macro_find_y_spin.setValue(200)
    window.macro_find_w_spin.setValue(3)
    window.macro_find_h_spin.setValue(2)
    window.macro_add_find_click.click()

    window.macro_step_list.setCurrentRow(0)
    QApplication.instance().processEvents()
    assert window.macro_find_x_spin.value() == 100
    window.macro_find_x_spin.setValue(50)
    window.macro_tolerance_spin.setValue(20)
    window.macro_not_found_combo.setCurrentIndex(window.macro_not_found_combo.findData("stop"))
    assert window.macro_apply_edit.isEnabled()
    window.macro_apply_edit.click()
    step = window.macro_steps()[0]
    assert step.region == (50, 200, 3, 2)
    assert step.tolerance == 20
    assert step.on_not_found == "stop"
    assert (255, 0, 0) in step.palette  # palette preserved


def test_edit_hotkeys_button_emits_settings(rig, qtbot):
    _, _, window = rig
    seen = []
    window.settings_requested.connect(lambda: seen.append(True))
    window.edit_hotkeys_button.click()
    assert seen == [True]


def test_macro_profile_empty_name_rejected(rig, qtbot):
    _, _, window = rig
    window.advanced_section.set_expanded(True)
    window.macro_add_click.click()
    window.macro_name_edit.setText("   ")
    window.macro_save_button.click()
    assert window.macro_store.list_names() == []
    assert window.macro_status_label.text() != ""
