import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton

from fakes import FakeMouse, wait_until
from steadyclick.core.clicker import Clicker
from steadyclick.core.config import AppConfig
from steadyclick.core.macro import FindColorStep, ImageMatchStep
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
    window.duration_spin.setValue(30_000)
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
    assert window.duration_spin.value() == 5_000
    assert window.jitter_spin.value() == 9


def test_hotkey_summary_matches_bindings(rig):
    _, _, window = rig
    text = window.hotkey_summary.text()
    assert "F6" in text and "F12" in text and "Ctrl+Shift+Q" in text


def test_hotkey_hints_follow_bindings(rig):
    from steadyclick.core.hotkeys import HotkeyBindings

    _, _, window = rig
    bindings = HotkeyBindings(macro_run="F2", macro_stop="F3", panic="F4")
    window.set_hotkey_bindings(bindings)
    summary = window.hotkey_summary.text()
    assert "F2" in summary and "F3" in summary and "F4" in summary
    footer = window.footer_hint.text()
    assert "F2" in footer and "F3" in footer and "F4" in footer
    assert "F2" in window.macro_run_button.toolTip()
    assert "F3" in window.macro_stop_button.toolTip()
    assert "F4" in window.panic_button.toolTip()
    assert "F4" in window.safety_note.text()


def test_macro_request_methods_are_idempotent(rig, qtbot):
    from steadyclick.core.macro import ClickStep, DelayStep

    mouse, _clicker, window = rig
    window._set_macro_steps([DelayStep(5000), ClickStep()])
    window.macro_status_label.setText("idle")
    before = window.macro_runner.snapshot()
    window.request_macro_stop()
    after = window.macro_runner.snapshot()
    assert after.last_stop_reason is before.last_stop_reason
    assert window.macro_status_label.text() == "idle"

    window.request_macro_run()
    qtbot.waitUntil(lambda: window.macro_runner.snapshot().is_running, timeout=3000)
    thread = window.macro_runner._thread
    window.request_macro_run()
    assert window.macro_runner._thread is thread
    window.request_macro_stop()
    assert wait_until(lambda: window.macro_runner.snapshot().state.value == "stopped")
    assert mouse.count == 0


def test_macro_request_run_with_no_steps_shows_status(rig):
    _, _, window = rig
    window._set_macro_steps(())
    window.macro_status_label.setText("")
    window.request_macro_run()
    assert not window.macro_runner.snapshot().is_running
    assert window.macro_status_label.text() != ""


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


def test_clamped_window_geometry():
    from steadyclick.ui.main_window import clamped_window_geometry

    screens = [(0, 0, 1920, 1080)]
    assert clamped_window_geometry(10, 10, 560, 600, screens) == (10, 10, 560, 600)
    # Too small -> raised to minimums; partially offscreen -> kept (intersects).
    assert clamped_window_geometry(-100, 0, 100, 100, screens) == (-100, 0, 480, 420)
    # Fully offscreen -> None (caller falls back to defaults).
    assert clamped_window_geometry(5000, 5000, 560, 600, screens) is None
    # Second monitor with negative origin.
    screens2 = [(0, 0, 1920, 1080), (-1920, 0, 1920, 1080)]
    assert clamped_window_geometry(-1500, 20, 560, 600, screens2) == (-1500, 20, 560, 600)


def test_window_is_compact(rig, qtbot):
    _, _, window = rig
    assert window.minimumSize().width() <= 520
    assert window.minimumSize().height() <= 480
    assert window.height() <= 680
    assert window.width() <= 640


def test_sticky_actions_live_outside_scroll_area(rig, qtbot):
    _, _, window = rig
    # Start / Stop now stay visible even when the content is scrolled deep.
    assert not window.scroll_area.isAncestorOf(window.start_stop_button)
    assert not window.scroll_area.isAncestorOf(window.panic_button)
    window.resize(480, 420)
    QApplication.instance().processEvents()
    assert window.start_stop_button.isVisible() is True
    assert window.panic_button.isVisible() is True


def test_click_mode_and_pattern_controls(rig, qtbot):
    _, _, window = rig
    assert window.click_mode_combo.currentData() == "toggle"
    window.click_mode_combo.setCurrentIndex(window.click_mode_combo.findData("burst"))
    assert window.clicks_check.isChecked() is True
    assert window.config_from_widgets().mode == "burst"
    window.click_mode_combo.setCurrentIndex(window.click_mode_combo.findData("timed"))
    assert window.duration_check.isChecked() is True
    assert window.config_from_widgets().mode == "timed"

    window.pattern_combo.setCurrentIndex(window.pattern_combo.findData("ramp_up"))
    assert window.pattern_end_spin.isEnabled() is True
    window.pattern_end_spin.setValue(50)
    cfg = window.config_from_widgets()
    assert cfg.pattern == "ramp_up"
    assert cfg.pattern_end_ms == 50


def test_tabs_autoclicker_first_and_macros_on_own_tab(rig, qtbot):
    _, _, window = rig
    QApplication.instance().processEvents()
    assert window.tabs.count() == 3
    assert window.tabs.tabText(0) == "Autoclicker"
    assert window.tabs.tabText(1) == "Macros"
    assert window.tabs.tabText(2) == "Advanced"
    # Macros is the default/focused screen (Macro Recorder style).
    assert window.tabs.tabText(window.tabs.currentIndex()) == "Macros"
    assert window.macro_step_list.isVisible() is True
    window.tabs.setCurrentIndex(0)
    QApplication.instance().processEvents()
    assert window.macro_step_list.isVisible() is False
    window.tabs.setCurrentIndex(1)
    QApplication.instance().processEvents()
    assert window.macro_edit_button.isVisible() is True


def test_autoclicker_options_collapsed_by_default(rig, qtbot):
    _, _, window = rig
    window.tabs.setCurrentIndex(0)
    QApplication.instance().processEvents()
    assert window.autoclick_options_section.is_expanded() is False
    assert window.pattern_combo.isVisible() is False
    assert window.click_mode_combo.isVisible() is False
    assert window.duration_check.isVisible() is False
    assert window.interval_spin.isVisible() is True


def test_update_check_no_update_uses_inline_status(rig, monkeypatch):
    _, _, window = rig
    from PySide6.QtWidgets import QMessageBox

    import steadyclick.update_check as uc

    monkeypatch.setattr(uc, "check_for_updates", lambda: None)
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("modal used")),
    )
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *a, **k: (_ for _ in ()).throw(AssertionError("modal used"))
    )
    window._on_check_updates()
    QApplication.instance().processEvents()
    assert window.update_status_label.isVisible() is True
    assert "latest" in window.update_status_label.text().lower()


def test_update_check_failure_uses_inline_status(rig, monkeypatch):
    _, _, window = rig
    from PySide6.QtWidgets import QMessageBox

    import steadyclick.update_check as uc

    def boom():
        raise RuntimeError("offline")

    monkeypatch.setattr(uc, "check_for_updates", boom)
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("modal used")),
    )
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *a, **k: (_ for _ in ()).throw(AssertionError("modal used"))
    )
    window._on_check_updates()
    QApplication.instance().processEvents()
    assert window.update_status_label.isVisible() is True
    assert "could not check" in window.update_status_label.text().lower()


def test_advanced_collapsed_by_default(rig, qtbot):
    _, _, window = rig
    window.tabs.setCurrentIndex(window.tabs.indexOf(window.advanced_page))
    QApplication.instance().processEvents()
    assert window.advanced_section.is_expanded() is False
    assert window.jitter_spin.isVisible() is False
    assert window.focus_check.isVisible() is False


def test_expanding_advanced_shows_advanced_controls(rig, qtbot):
    _, _, window = rig
    window.resize(600, 660)
    window.tabs.setCurrentIndex(window.tabs.indexOf(window.advanced_page))
    window.advanced_section.set_expanded(True)
    QApplication.instance().processEvents()
    assert window.jitter_spin.isVisible() is True
    assert window.focus_check.isVisible() is True


def test_basic_controls_present_at_minimum_size(rig, qtbot):
    _, _, window = rig
    window.resize(480, 420)
    QApplication.instance().processEvents()
    # Macro Recorder-style default: macro screen is the focused screen.
    assert window.tabs.tabText(window.tabs.currentIndex()) == "Macros"
    assert window.macro_record_button.isVisible() is True
    assert window.macro_run_button.isVisible() is True
    assert window.macro_step_list.isVisible() is True
    assert window.panic_button.isVisible() is True
    # Autoclicker controls remain reachable.
    window.tabs.setCurrentWidget(window.scroll_area)
    QApplication.instance().processEvents()
    assert window.start_stop_button.isVisible() is True
    assert window.interval_spin.isVisible() is True
    # Scroll area exists so nothing is clipped away at small sizes.
    assert window.scroll_area is not None


def _open_builder(window):
    window.macro_edit_button.click()
    QApplication.instance().processEvents()
    dialog = window._builder_dialog
    assert dialog is not None, "Macro Builder dialog did not open"
    return dialog


def _builder_add_click_delay(window, delay_ms=250):
    dialog = _open_builder(window)
    dialog.add_click_button.click()
    dialog.add_delay_button.click()
    dialog.delay_spin.setValue(delay_ms)
    dialog.accept()
    QApplication.instance().processEvents()
    return dialog


def test_macro_panel_add_remove_clear(rig, qtbot, monkeypatch):
    _, _, window = rig
    from PySide6.QtWidgets import QMessageBox

    from steadyclick.core.macro import DelayStep

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)

    _builder_add_click_delay(window, delay_ms=250)
    steps = window.macro_steps()
    assert len(steps) == 2 and steps[1] == DelayStep(250)

    dialog = _open_builder(window)
    dialog.step_list.setCurrentRow(0)
    dialog.delete_button.click()
    dialog.accept()
    QApplication.instance().processEvents()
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
    dialog = _open_builder(window)
    dialog.add_click_button.click()
    dialog.accept()
    QApplication.instance().processEvents()
    window.macro_loops_spin.setValue(2)
    window.macro_run_button.click()
    assert wait_until(lambda: mouse.count >= 2)
    assert wait_until(lambda: window.macro_runner.snapshot().state.value == "stopped")


def test_macro_dry_run_never_clicks(rig, qtbot):
    mouse, clicker, window = rig
    window.advanced_section.set_expanded(True)
    dialog = _open_builder(window)
    dialog.add_click_button.click()
    dialog.add_key_button.click()
    dialog.accept()
    QApplication.instance().processEvents()
    window.macro_dry_run_button.click()
    assert wait_until(lambda: window.macro_runner.snapshot().state.value == "stopped")
    assert mouse.count == 0
    assert window.macro_runner._keyboard.taps == []
    assert window.macro_runner.snapshot().dry_run is True


def test_macro_running_step_is_highlighted(rig, qtbot):
    from steadyclick.ui.theme import theme_tokens

    mouse, clicker, window = rig
    window.set_config(AppConfig(theme="light"))
    expected = theme_tokens(False)["row_running_bg"].lower()
    window.advanced_section.set_expanded(True)
    dialog = _open_builder(window)
    dialog.add_click_button.click()
    dialog.add_delay_button.click()
    dialog.delay_spin.setValue(600)
    dialog.accept()
    QApplication.instance().processEvents()
    window.macro_run_button.click()

    def _delay_highlighted():
        item = window.macro_step_list.item(1)
        return item is not None and item.background().color().name() == expected

    # During the 600 ms delay step (index 1) its row is highlighted via
    # background (not selection, so it never fights the user's selection).
    qtbot.waitUntil(_delay_highlighted, timeout=3000)
    window.macro_runner.panic_stop()


def test_running_row_highlight_uses_theme_tokens_for_dark_and_contrast(rig):
    from steadyclick.core.macro import ClickStep
    from steadyclick.ui.theme import theme_tokens

    _, _, window = rig
    window.set_config(AppConfig(theme="dark"))
    window._set_macro_steps([ClickStep(), ClickStep()])
    window._highlight_running_row(0)
    assert (
        window.macro_step_list.item(0).background().color().name()
        == theme_tokens(True)["row_running_bg"].lower()
    )
    assert window.macro_step_list.item(1).background().style() == Qt.BrushStyle.NoBrush

    window.set_config(AppConfig(theme="contrast"))
    assert window.macro_step_list.item(0).background().style() == Qt.BrushStyle.NoBrush


def test_macro_status_state_property_tracks_lifecycle(rig, qtbot):
    from steadyclick.core.macro import ClickStep, DelayStep

    mouse, _, window = rig
    label = window.macro_status_label
    assert label.objectName() == "macroStatus"
    assert label.accessibleName() == "Macro status"
    assert label.property("macroState") == "idle"

    window._set_macro_steps([DelayStep(5000), ClickStep()])
    window.macro_run_button.click()
    qtbot.waitUntil(lambda: label.property("macroState") == "running", timeout=3000)
    assert label.text().startswith("Running:")
    assert window.macro_run_button.isEnabled() is False
    assert window.macro_dry_run_button.isEnabled() is False
    assert window.macro_stop_button.isEnabled() is True

    window.macro_stop_button.click()
    assert wait_until(lambda: window.macro_runner.snapshot().state.value == "stopped")
    qtbot.waitUntil(lambda: label.property("macroState") == "idle", timeout=3000)
    assert window.macro_run_button.isEnabled() is True
    assert window.macro_dry_run_button.isEnabled() is True
    assert window.macro_stop_button.isEnabled() is False
    assert mouse.count == 0


def test_macro_dry_run_status_uses_dry_run_state(rig, qtbot):
    from steadyclick.core.macro import ClickStep, DelayStep

    _, _, window = rig
    window._set_macro_steps([DelayStep(5000), ClickStep()])
    window.macro_dry_run_button.click()
    qtbot.waitUntil(
        lambda: window.macro_status_label.property("macroState") == "dry_run", timeout=3000
    )
    assert window.macro_status_label.text().startswith("Dry run:")
    window.macro_stop_button.click()
    assert wait_until(lambda: window.macro_runner.snapshot().state.value == "stopped")


def test_macro_status_error_state_and_message(rig, monkeypatch):
    from steadyclick.core.macro import MacroSnapshot, MacroState
    from steadyclick.core.state import StopReason

    _, _, window = rig
    snap = MacroSnapshot(
        state=MacroState.ERROR,
        step_index=0,
        loops_done=0,
        steps_done=1,
        elapsed_ms=10,
        last_stop_reason=StopReason.ERROR,
        last_error="screen capture failed",
    )
    monkeypatch.setattr(window.macro_runner, "snapshot", lambda: snap)
    window._update_macro_status()
    assert window.macro_status_label.property("macroState") == "error"
    assert "screen capture failed" in window.macro_status_label.text()


def test_macro_status_cache_skips_redundant_updates(rig, monkeypatch):
    _, _, window = rig
    window._update_macro_status()
    calls = []
    monkeypatch.setattr(
        window, "_set_macro_status", lambda text, state: calls.append((text, state))
    )
    window._update_macro_status()
    window._update_macro_status()
    assert calls == []


def test_icon_controls_have_accessible_names(rig, qtbot):
    _, _, window = rig
    assert window.interval_minus.accessibleName() != ""
    assert window.interval_plus.accessibleName() != ""


def test_macro_move_step_up_down(rig, qtbot):
    _, _, window = rig
    from steadyclick.core.macro import ClickStep, DelayStep

    _builder_add_click_delay(window)
    dialog = _open_builder(window)
    dialog.step_list.setCurrentRow(1)
    dialog.move_up_button.click()
    steps = dialog.result_steps()
    assert isinstance(steps[0], DelayStep) and isinstance(steps[1], ClickStep)
    assert dialog.step_list.currentRow() == 0
    dialog.move_up_button.click()  # at top: no-op
    assert dialog.result_steps() == steps
    dialog.move_down_button.click()
    assert isinstance(dialog.result_steps()[0], ClickStep)
    dialog.accept()
    QApplication.instance().processEvents()
    assert isinstance(window.macro_steps()[0], ClickStep)


def test_macro_edit_delay_in_place(rig, qtbot):
    mouse, clicker, window = rig
    from steadyclick.core.macro import ClickStep, DelayStep

    _builder_add_click_delay(window, delay_ms=250)
    dialog = _open_builder(window)
    dialog.step_list.setCurrentRow(1)
    QApplication.instance().processEvents()
    assert dialog.delay_spin.value() == 250
    dialog.delay_spin.setValue(750)
    dialog.accept()
    QApplication.instance().processEvents()
    steps = window.macro_steps()
    assert isinstance(steps[0], ClickStep)
    assert steps[1] == DelayStep(750)
    assert mouse.count == 0


def test_macro_edit_click_button_in_place(rig, qtbot):
    _, _, window = rig
    from steadyclick.core.macro import ClickStep

    dialog = _open_builder(window)
    dialog.add_click_button.click()
    row = len(dialog.result_steps()) - 1
    dialog.step_list.setCurrentRow(row)
    dialog.click_button_combo.setCurrentIndex(dialog.click_button_combo.findData("right"))
    dialog.accept()
    QApplication.instance().processEvents()
    assert window.macro_steps()[0] == ClickStep(MouseButton.RIGHT)


def test_macro_add_fixed_click_uses_spins_and_radio(rig, qtbot):
    mouse, _, window = rig
    from steadyclick.core.macro import ClickStep

    window.advanced_section.set_expanded(True)
    dialog = _open_builder(window)
    dialog.add_fixed_button.click()
    row = len(dialog.result_steps()) - 1
    dialog.step_list.setCurrentRow(row)
    dialog.fixed_button_combo.setCurrentIndex(dialog.fixed_button_combo.findData("right"))
    dialog.fixed_x_spin.setValue(120)
    dialog.fixed_y_spin.setValue(340)
    dialog.accept()
    QApplication.instance().processEvents()
    assert window.macro_steps() == (ClickStep(MouseButton.RIGHT, x=120, y=340),)
    assert mouse.count == 0


def test_macro_from_cursor_fills_spins_without_clicking(rig, qtbot):
    mouse, _, window = rig
    window.advanced_section.set_expanded(True)
    mouse.pos = (55, 66)
    dialog = _open_builder(window)
    dialog.add_fixed_button.click()
    dialog.fixed_cursor_button.click()
    assert dialog.fixed_x_spin.value() == 55
    assert dialog.fixed_y_spin.value() == 66
    dialog.accept()
    QApplication.instance().processEvents()
    assert mouse.count == 0
    step = window.macro_steps()[0]
    assert (step.x, step.y) == (55, 66)


def test_macro_list_supports_drag_reorder(rig, qtbot):
    from PySide6.QtWidgets import QAbstractItemView

    _, _, window = rig
    from steadyclick.core.macro import ClickStep, DelayStep

    window.button_left.setChecked(True)
    dialog = _open_builder(window)
    dialog.add_click_button.click()
    dialog.add_delay_button.click()
    dialog.add_click_button.click()
    # Make the last click a right click via its inspector.
    dialog.step_list.setCurrentRow(2)
    dialog.click_button_combo.setCurrentIndex(dialog.click_button_combo.findData("right"))
    dialog.accept()
    QApplication.instance().processEvents()
    assert window.macro_step_list.dragDropMode() == QAbstractItemView.DragDropMode.InternalMove

    item = window.macro_step_list.takeItem(0)
    window.macro_step_list.insertItem(2, item)
    window._macro_sync_from_list()
    assert window.macro_steps() == (
        DelayStep(100),
        ClickStep(MouseButton.RIGHT),
        ClickStep(MouseButton.LEFT),
    )


def _red_frame():
    from steadyclick.core.pixels import ScreenFrame

    black = (0, 0, 0)
    red = (255, 0, 0)
    pixels = [black] * (30 * 20)
    pixels[11 * 30 + 17] = red
    return ScreenFrame(30, 20, tuple(pixels), origin_x=100, origin_y=200)


def _builder_with_find_step(window):
    from fakes import FakeScreen

    window.macro_runner._screen = FakeScreen(_red_frame())
    window._pick_region = lambda: (0, 0, 30, 20)
    dialog = _open_builder(window)
    dialog.add_find_button.click()
    return dialog


def test_find_color_capture_add_and_test_scan(rig, qtbot):
    from steadyclick.core.macro import FindColorStep

    mouse, _, window = rig
    window.advanced_section.set_expanded(True)
    dialog = _builder_with_find_step(window)
    dialog.find_pick_object_button.click()
    assert (255, 0, 0) in [tuple(c) for c in dialog._find_palette]
    dialog._find_remove_color(dialog._find_palette.index((0, 0, 0)))
    assert mouse.count == 0

    dialog.find_x_spin.setValue(100)
    dialog.find_y_spin.setValue(200)
    dialog.find_w_spin.setValue(300)
    dialog.find_h_spin.setValue(180)
    dialog.accept()
    QApplication.instance().processEvents()

    steps = window.macro_steps()
    assert len(steps) == 1 and isinstance(steps[0], FindColorStep)
    assert steps[0].region == (100, 200, 300, 180)
    assert (255, 0, 0) in steps[0].palette

    # Test scan lives in the builder inspector and never clicks.
    dialog = _open_builder(window)
    dialog.find_test_scan_button.click()
    assert "117" in dialog.status_label.text()
    assert mouse.count == 0
    dialog.reject()


def test_find_color_empty_palette_guard(rig, qtbot):
    _, _, window = rig
    window.advanced_section.set_expanded(True)
    dialog = _builder_with_find_step(window)
    dialog.find_pick_object_button.click()
    while dialog._find_palette:
        dialog._find_remove_color(0)
    assert "empty" in dialog.status_label.text()
    dialog.reject()


def test_find_color_edit_round_trip(rig, qtbot):
    _, _, window = rig
    window.advanced_section.set_expanded(True)
    dialog = _builder_with_find_step(window)
    dialog.find_pick_object_button.click()
    dialog._find_remove_color(dialog._find_palette.index((0, 0, 0)))
    dialog.accept()
    QApplication.instance().processEvents()

    dialog = _open_builder(window)
    dialog.step_list.setCurrentRow(0)
    QApplication.instance().processEvents()
    dialog.find_x_spin.setValue(50)
    dialog.find_tolerance_spin.setValue(20)
    dialog.find_not_found_combo.setCurrentIndex(dialog.find_not_found_combo.findData("stop"))
    dialog.accept()
    QApplication.instance().processEvents()
    step = window.macro_steps()[0]
    assert step.region[0] == 50
    assert step.tolerance == 20
    assert step.on_not_found == "stop"
    assert (255, 0, 0) in step.palette


def test_edit_hotkeys_button_emits_settings(rig, qtbot):
    _, _, window = rig
    seen = []
    window.settings_requested.connect(lambda: seen.append(True))
    window.edit_hotkeys_button.click()
    assert seen == [True]


def test_macro_profile_save_and_load(rig, qtbot, tmp_path, monkeypatch):
    mouse, clicker, window = rig
    from PySide6.QtWidgets import QMessageBox

    from steadyclick.core.profiles import MacroStore

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)

    _builder_add_click_delay(window, delay_ms=300)
    window.macro_loops_spin.setValue(3)
    window.macro_name_edit.setText("greeting")
    window.macro_save_button.click()
    assert "greeting" in window.macro_store.list_names()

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
    assert MacroStore(tmp_path / "macros.json").get("greeting").loops == 3


def test_macro_profile_overwrite_and_delete(rig, qtbot, monkeypatch):
    _, _, window = rig
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)

    _builder_add_click_delay(window)
    window.macro_name_edit.setText("demo")
    window.macro_save_button.click()
    window.macro_loops_spin.setValue(7)
    window.macro_save_button.click()
    assert window.macro_store.list_names() == ["demo"]
    assert window.macro_store.get("demo").loops == 7

    window.macro_profile_combo.setCurrentText("demo")
    window.macro_delete_button.click()
    assert window.macro_store.list_names() == []
    assert window.macro_profile_combo.findText("demo") < 0


def test_macro_profile_empty_name_rejected(rig, qtbot):
    _, _, window = rig
    _builder_add_click_delay(window)
    window.macro_name_edit.setText("   ")
    window.macro_save_button.click()
    assert window.macro_store.list_names() == []
    assert window.macro_status_label.text() != ""


def test_trial_five_clicks_bounds_and_restores_limits(rig, qtbot):
    mouse, clicker, window = rig
    window.interval_spin.setValue(50)
    window.duration_check.setChecked(True)
    window.duration_spin.setValue(30_000)
    window.clicks_check.setChecked(True)
    window.clicks_spin.setValue(42)

    window.trial_5_button.click()
    assert wait_until(lambda: mouse.count >= 5)
    assert wait_until(lambda: clicker.snapshot().state.value == "stopped")
    import time

    time.sleep(0.15)
    assert mouse.count == 5
    # Prior limit fields restored after the trial (on the GUI poll timer).
    qtbot.waitUntil(lambda: window.clicks_spin.value() == 42, timeout=3000)
    assert window.duration_spin.value() == 30_000
    assert window.clicks_check.isChecked() is True


def test_click_pad_reflects_run_count(rig, qtbot):
    mouse, clicker, window = rig
    window.interval_spin.setValue(50)
    window.start_stop_button.click()
    assert wait_until(lambda: mouse.count >= 2)
    window.panic_button.click()
    assert wait_until(lambda: clicker.snapshot().state.value == "stopped")
    qtbot.waitUntil(
        lambda: int(window.click_pad_count.text().rsplit(":", 1)[-1].strip().split()[0]) >= 2,
        timeout=3000,
    )


def test_pulse_suppressed_when_feedback_disabled(rig, qtbot):
    from steadyclick.core.config import AppConfig

    mouse, clicker, window = rig
    window.set_config(AppConfig(click_feedback=False, interval_ms=50))
    window.start_stop_button.click()
    assert wait_until(lambda: mouse.count >= 3)
    window.panic_button.click()
    QApplication.instance().processEvents()
    assert window.click_pulse.isVisible() is False


def test_macro_library_grid_shows_saved_cards(rig, qtbot):
    _, _, window = rig
    from steadyclick.core.macro import ClickStep, Macro

    window.tabs.setCurrentIndex(1)
    window.macro_store.save(Macro("alpha", steps=(ClickStep(),), loops=2))
    window.macro_store.save(Macro("beta", steps=(ClickStep(), ClickStep()), loops=1))
    window._refresh_macro_library()
    QApplication.instance().processEvents()

    cards = [w for w in window.findChildren(QFrame) if w.property("profileName")]
    assert sorted(c.property("profileName") for c in cards) == ["alpha", "beta"]
    alpha = next(c for c in cards if c.property("profileName") == "alpha")
    texts = " ".join(label.text() for label in alpha.findChildren(QLabel))
    assert "alpha" in texts and "1 steps" in texts

    load_buttons = [b for b in alpha.findChildren(QPushButton) if b.text() == "Load"]
    assert load_buttons
    load_buttons[0].click()
    QApplication.instance().processEvents()
    assert window.macro_name_edit.text() == "alpha"
    assert len(window.macro_steps()) == 1


def _card_names(window):
    return [
        w.property("profileName") for w in window.findChildren(QFrame) if w.property("profileName")
    ]


def _seed_library(window):
    from steadyclick.core.macro import ClickStep, Macro

    window.macro_store.save(Macro("alpha", steps=(ClickStep(),), loops=1))
    window.macro_store.save(Macro("beta", steps=(ClickStep(),), loops=1))
    window.macro_store.save(Macro("gamma", steps=(ClickStep(),), loops=1))
    window.macro_store.set_folder("alpha", "Work")
    window.macro_store.set_folder("gamma", "Work")
    window.macro_store.set_favorite("alpha", True)
    window.macro_store.touch("beta")
    window.macro_store.touch("alpha")  # alpha most recent
    window._refresh_macro_library()
    QApplication.instance().processEvents()


def _combo_index_by_data(combo, value):
    for i in range(combo.count()):
        if combo.itemData(i) == value:
            return i
    raise AssertionError(
        f"{value!r} not in combo {[combo.itemData(i) for i in range(combo.count())]}"
    )


def test_library_folder_and_favorite_filters(rig, qtbot):
    _, _, window = rig
    window.tabs.setCurrentIndex(1)
    _seed_library(window)
    assert sorted(_card_names(window)) == ["alpha", "beta", "gamma"]

    window.macro_folder_combo.setCurrentIndex(
        _combo_index_by_data(window.macro_folder_combo, "Work")
    )
    QApplication.instance().processEvents()
    assert sorted(_card_names(window)) == ["alpha", "gamma"]

    window.macro_folder_combo.setCurrentIndex(
        _combo_index_by_data(window.macro_folder_combo, "favorites")
    )
    QApplication.instance().processEvents()
    assert _card_names(window) == ["alpha"]


def test_library_recent_order_and_search(rig, qtbot):
    _, _, window = rig
    window.tabs.setCurrentIndex(1)
    _seed_library(window)
    window.macro_folder_combo.setCurrentIndex(
        _combo_index_by_data(window.macro_folder_combo, "recent")
    )
    QApplication.instance().processEvents()
    assert _card_names(window)[0] == "alpha"  # touched last

    window.macro_folder_combo.setCurrentIndex(
        _combo_index_by_data(window.macro_folder_combo, "all")
    )
    window.macro_search_edit.setText("alp")
    QApplication.instance().processEvents()
    assert _card_names(window) == ["alpha"]


def test_library_star_and_folder_buttons(rig, qtbot, monkeypatch):
    _, _, window = rig
    window.tabs.setCurrentIndex(1)
    _seed_library(window)
    beta_card = next(c for c in window.findChildren(QFrame) if c.property("profileName") == "beta")
    star = next(
        b for b in beta_card.findChildren(QPushButton) if b.accessibleName().startswith("Favorite")
    )
    star.click()
    assert window.macro_store.metadata("beta").favorite is True

    monkeypatch.setattr(
        "steadyclick.ui.main_window.QInputDialog.getText",
        staticmethod(lambda *a, **k: ("Trips", True)),
    )
    folder_btn = next(b for b in beta_card.findChildren(QPushButton) if b.text() == "Folder…")
    folder_btn.click()
    assert window.macro_store.metadata("beta").folder == "Trips"


def test_library_cards_use_plain_text_and_checkable_favorite(rig):
    _, _, window = rig
    window.tabs.setCurrentIndex(1)
    _seed_library(window)

    def _emoji_like(text: str) -> bool:
        return any(ord(ch) >= 0x2600 for ch in text)

    combo_texts = [
        window.macro_folder_combo.itemText(i) for i in range(window.macro_folder_combo.count())
    ]
    assert combo_texts == ["All macros", "Favorites", "Recent", "Work"]
    assert not any(_emoji_like(text) for text in combo_texts)

    cards = [c for c in window.findChildren(QFrame) if c.property("profileName")]
    for card in cards:
        texts = [b.text() for b in card.findChildren(QPushButton)]
        texts += [label.text() for label in card.findChildren(QLabel)]
        assert not any(_emoji_like(text) for text in texts), texts
        assert not any("★" in text or "☆" in text or "📁" in text for text in texts)

    alpha_card = next(c for c in cards if c.property("profileName") == "alpha")
    fav = next(
        b for b in alpha_card.findChildren(QPushButton) if b.accessibleName() == "Favorite alpha"
    )
    assert fav.isCheckable() and fav.isChecked() is True
    assert fav.text() == "Favorite"
    assert "Checked" in fav.accessibleDescription()
    assert "Remove" in fav.toolTip()
    load_btn = next(b for b in alpha_card.findChildren(QPushButton) if b.text() == "Load")
    assert load_btn.accessibleName() == "Load alpha"
    delete_btn = next(b for b in alpha_card.findChildren(QPushButton) if b.text() == "Delete")
    assert delete_btn.accessibleName() == "Delete alpha"
    assert "Work" in " ".join(label.text() for label in alpha_card.findChildren(QLabel))


def test_recording_flow_inserts_steps_into_builder(rig, qtbot):
    from steadyclick.core.macro import ClickStep
    from steadyclick.core.recording import RecordingResult
    from steadyclick.core.state import MouseButton

    _mouse, _clicker, window = rig

    class FakeRecorder:
        def __init__(self):
            self.recording = False
            self.event_count = 3
            self.excluded_apps = set()

        @property
        def is_recording(self):
            return self.recording

        def elapsed_s(self):
            return 1.0

        def start(self):
            self.recording = True
            return True

        def stop(self):
            self.recording = False
            return RecordingResult(
                steps=(ClickStep(MouseButton.LEFT, x=10, y=10),),
                skipped_char_events=2,
                dropped_events=1,
            )

        def discard(self):
            self.recording = False

    window._recorder = FakeRecorder()
    dialog = _open_builder(window)
    dialog.record_button.click()
    QApplication.instance().processEvents()
    assert window._recorder.recording is True
    assert window._pill.isVisible() is True

    dialog.record_button.click()
    QApplication.instance().processEvents()
    assert dialog.result_steps() == [ClickStep(MouseButton.LEFT, x=10, y=10)]
    assert "2" in dialog.status_label.text()  # skipped typed chars reported
    assert "total estimated duration" in dialog.status_label.text()
    assert "Typed text is not captured." in dialog.status_label.text()
    assert window._pill.isVisible() is False


def test_main_window_macros_tab_empty_hint(rig):
    mouse, clicker, window = rig
    labels = [w for w in window.findChildren(QLabel) if w.objectName() == "macroEmptyHint"]
    assert labels
    assert "No macros yet" in labels[0].text()


def test_macro_step_list_shows_empty_hint(rig):
    mouse, clicker, window = rig
    labels = [w for w in window.findChildren(QLabel) if w.objectName() == "macroStepsEmptyHint"]
    assert labels
    assert "No steps yet" in labels[0].text()
    assert not labels[0].isHidden()


def test_advanced_inner_section_not_double_labeled(rig):
    _, _, window = rig
    assert window.advanced_section.title() != "Advanced"


def test_find_image_buttons_have_accessible_names(rig):
    _, _, window = rig
    assert window.find_image_pick_button.accessibleName()
    assert window.find_image_test_button.accessibleName()
    assert window.find_image_pick_button.toolTip()
    assert window.find_image_test_button.toolTip()


def test_macro_screen_is_compact_and_action_focused(rig):
    _, _, window = rig
    # main screen should keep action list dominant; no redundant how-it-works banner
    hints = [w for w in window.findChildren(QLabel) if w.objectName() == "macroHowItWorksHint"]
    assert not hints or hints[0].isHidden()


def test_clear_steps_asks_for_confirmation(rig, monkeypatch):
    _, _, window = rig
    from PySide6.QtWidgets import QMessageBox

    _builder_add_click_delay(window)
    called = {}

    def fake_question(*a, **k):
        called["asked"] = True
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", fake_question)
    window._macro_clear_steps()
    assert called.get("asked") is True
    assert len(window.macro_steps()) == 2


def test_delete_profile_asks_for_confirmation(rig, monkeypatch):
    _, _, window = rig
    from PySide6.QtWidgets import QMessageBox

    _builder_add_click_delay(window)
    window.macro_name_edit.setText("demo")
    window.macro_save_button.click()
    assert window.macro_store.list_names() == ["demo"]
    window.macro_profile_combo.setCurrentText("demo")

    called = {}

    def fake_question(*a, **k):
        called["asked"] = True
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", fake_question)
    window._macro_delete_profile()
    assert called.get("asked") is True
    assert window.macro_store.list_names() == ["demo"]


def test_find_image_no_match_does_not_show_modal(rig, monkeypatch, tmp_path):
    _, _, window = rig
    from PySide6.QtWidgets import QMessageBox

    from steadyclick.core.macro import ScreenFrame

    called = {}
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: called.setdefault("info", True))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: called.setdefault("warn", True))

    window._find_image_template_path = str(tmp_path / "tpl.png")
    monkeypatch.setattr(window, "_pick_region", lambda: (0, 0, 10, 10))
    monkeypatch.setattr(
        window.macro_runner,
        "capture_region",
        lambda region: ScreenFrame(
            10, 10, ((0, 0, 0),) * 100, origin_x=0, origin_y=0, pixel_scale=1.0
        ),
    )

    import steadyclick.core.imaging as imaging_mod
    import steadyclick.core.screen as screen_mod

    monkeypatch.setattr(screen_mod, "load_image_frame", lambda path: object())
    monkeypatch.setattr(imaging_mod, "best_template_match", lambda *a, **k: None)

    window._on_find_image()

    assert called == {}
    assert "no match" in window.find_image_status.text().lower()


def test_macros_tab_has_record_edit_play_primary_actions(rig):
    _, _, window = rig
    assert window.macro_record_button.text() == "Record"
    assert window.macro_edit_button.text() in ("Edit macro…", "Edit")
    assert window.macro_run_button.text() == "Play"
    assert window.macro_stop_button.text() == "Stop"
    assert window.macro_record_button.toolTip()
    texts = [
        window.macro_record_button.text(),
        window.macro_edit_button.text(),
        window.macro_run_button.text(),
        window.macro_stop_button.text(),
    ]
    assert texts[0] == "Record"
    assert texts[2] == "Play"
    assert texts[3] == "Stop"


def test_macro_panel_hides_management_controls_by_default(rig):
    _, _, window = rig
    # simple main screen: list + recorder toolbar visible; management hidden by default
    assert window.macro_step_list.isVisible() is True
    assert window.macro_manage_section.is_expanded() is False


def test_macro_panel_has_pixel_and_image_search_quick_add(rig):
    _, _, window = rig
    assert window.macro_add_pixel_search_button.text() == "Pixel search"
    assert window.macro_add_image_search_button.text() == "Image search"

    window.macro_add_pixel_search_button.click()
    QApplication.instance().processEvents()
    dialog = window._builder_dialog
    assert dialog is not None
    assert isinstance(dialog._steps[-1], FindColorStep)
    assert dialog.step_list.currentRow() == len(dialog._steps) - 1
    assert "pick" in dialog.status_label.text().lower()
    assert dialog.find_pick_object_button.isEnabled()
    dialog.reject()

    window.macro_add_image_search_button.click()
    QApplication.instance().processEvents()
    dialog = window._builder_dialog
    assert dialog is not None
    assert isinstance(dialog._steps[-1], ImageMatchStep)
    assert dialog.step_list.currentRow() == len(dialog._steps) - 1
    assert "image" in dialog.status_label.text().lower()
    assert dialog.find_pick_image_button.isEnabled()
    dialog.reject()


def test_macro_list_uses_human_friendly_labels_not_coord_dumps(rig):
    _, _, window = rig
    from steadyclick.core.macro import ClickStep, MoveStep

    window._set_macro_steps([ClickStep(x=120, y=340), MoveStep(x=10, y=20)])
    texts = [window.macro_step_list.item(i).text() for i in range(window.macro_step_list.count())]
    assert any("Click" in t for t in texts)
    assert all("(120, 340)" not in t for t in texts)
    assert all("(10, 20)" not in t for t in texts)
    # details still available via tooltip
    tooltips = [
        window.macro_step_list.item(i).toolTip() for i in range(window.macro_step_list.count())
    ]
    assert any("120" in t and "340" in t for t in tooltips)


def test_macro_empty_hint_mentions_record(rig):
    _, _, window = rig
    labels = [w for w in window.findChildren(QLabel) if w.objectName() == "macroStepsEmptyHint"]
    assert labels
    text = labels[0].text().lower()
    assert "record" in text
