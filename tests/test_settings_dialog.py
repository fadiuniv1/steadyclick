import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent

from steadyclick.core.hotkeys import HotkeyBindings
from steadyclick.ui.hotkey_editor import HotkeyLineEdit, spec_from_key_event
from steadyclick.ui.settings_dialog import SettingsDialog


@pytest.fixture
def dialog(qtbot):
    d = SettingsDialog(HotkeyBindings(), theme="dark", close_to_tray=True)
    qtbot.addWidget(d)
    d.show()
    return d


def test_settings_dialog_has_tabs(dialog, qtbot):
    assert dialog.tabs.count() == 3
    assert [dialog.tabs.tabText(i) for i in range(3)] == ["Hotkeys", "Appearance", "Behavior"]
    # Appearance controls live (and only appear) on their tab.
    assert dialog.theme_combo.isVisible() is False
    dialog.tabs.setCurrentIndex(1)
    from PySide6.QtWidgets import QApplication

    QApplication.instance().processEvents()
    assert dialog.theme_combo.isVisible() is True


def test_tab_switch_preserves_hotkey_edits(dialog, qtbot):
    dialog._edits["panic"].set_value("F6")  # duplicate of toggle
    dialog._validate()
    assert not dialog._ok_button.isEnabled()
    dialog.tabs.setCurrentIndex(2)
    dialog.tabs.setCurrentIndex(0)
    assert dialog._edits["panic"].value() == "F6"
    assert not dialog._ok_button.isEnabled()


def test_dialog_loads_current_values(dialog):
    assert dialog.bindings() == HotkeyBindings()
    assert dialog.theme() == "dark"
    assert dialog.close_to_tray() is True
    assert dialog._ok_button.isEnabled()


def test_duplicate_hotkey_blocks_apply(dialog):
    dialog._edits["panic"].set_value("F6")
    dialog._validate()
    assert not dialog._ok_button.isEnabled()
    assert "F6" in dialog.validation_label.text()


def test_reset_defaults(dialog):
    dialog._edits["toggle"].set_value("F2")
    dialog._edits["macro_stop"].set_value("F3")
    dialog._reset_defaults()
    assert dialog.bindings() == HotkeyBindings()
    assert dialog._edits["macro_stop"].value() == "F11"
    assert dialog.theme() == "system"
    assert dialog.close_to_tray() is False


def test_macro_hotkey_rows_validate_and_reset(dialog):
    from steadyclick.ui.settings_dialog import ACTIONS

    actions = dict(ACTIONS)
    assert {"macro_run", "macro_stop"} <= set(actions)
    assert dialog._edits["macro_run"].value() == "F10"
    assert dialog._edits["macro_stop"].value() == "F11"
    dialog._edits["macro_run"].set_value("F6")  # duplicate of toggle
    dialog._validate()
    assert not dialog._ok_button.isEnabled()
    assert "F6" in dialog.validation_label.text()
    dialog._reset_defaults()
    assert dialog.bindings() == HotkeyBindings()
    assert dialog._ok_button.isEnabled()
    assert dialog.validation_label.text() == ""


def test_spec_from_function_key_event():
    event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_F6, Qt.NoModifier)
    assert spec_from_key_event(event) == "F6"


def test_spec_from_ctrl_shift_letter():
    event = QKeyEvent(
        QKeyEvent.Type.KeyPress,
        Qt.Key.Key_Q,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
        text="Q",
    )
    assert spec_from_key_event(event) == "Ctrl+Shift+Q"


def test_spec_ignores_bare_modifier():
    event = QKeyEvent(
        QKeyEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier
    )
    assert spec_from_key_event(event) is None


def test_recorder_captures_key_press(qtbot):
    edit = HotkeyLineEdit("F6")
    qtbot.addWidget(edit)
    edit.show()
    edit.start_recording()
    assert edit.recording
    event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_F9, Qt.NoModifier)
    edit.keyPressEvent(event)
    assert edit.value() == "F9"
    assert not edit.recording


def test_behavior_tab_contains_visibility_and_motion_controls(dialog):
    from PySide6.QtWidgets import QCheckBox

    assert dialog.behavior_page.findChild(QCheckBox, "clickFeedbackCheck") is not None
    assert dialog.behavior_page.findChild(QCheckBox, "reduceMotionCheck") is not None
    assert dialog.appearance_page.findChild(QCheckBox, "clickFeedbackCheck") is None
    assert dialog.appearance_page.findChild(QCheckBox, "reduceMotionCheck") is None


def test_settings_tabs_have_guidance(dialog):
    from PySide6.QtWidgets import QLabel

    for name in ("hotkeysPageGuidance", "appearancePageGuidance", "behaviorPageGuidance"):
        labels = [w for w in dialog.findChildren(QLabel) if w.objectName() == name]
        assert labels, f"missing {name}"


def test_settings_hotkeys_has_single_guidance_label(dialog):
    from PySide6.QtWidgets import QLabel

    labels = [
        w for w in dialog.findChildren(QLabel) if "key combination" in (w.text() or "").lower()
    ]
    assert len(labels) == 1


def test_settings_capture_buttons_have_action_names(dialog):
    name = dialog._record_buttons["toggle"].accessibleName()
    assert name.startswith("Capture ")
    assert "hotkey" in name.lower()
    # includes the action label, not a generic bare "Capture"
    assert "Start" in name
    assert dialog._record_buttons["toggle"].toolTip()
