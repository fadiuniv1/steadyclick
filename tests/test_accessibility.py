"""Accessibility audit: every interactive control must be nameable by AT."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QLineEdit,
    QListWidget,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QWidget,
)

from fakes import FakeKeyboard, FakeMouse, FakeScreen
from steadyclick.core.clicker import Clicker
from steadyclick.core.config import AppConfig
from steadyclick.core.hotkeys import HotkeyBindings
from steadyclick.core.macro import ClickStep, MacroRunner
from steadyclick.core.pixels import ScreenFrame
from steadyclick.core.profiles import MacroStore
from steadyclick.ui.macro_builder import MacroBuilderDialog
from steadyclick.ui.main_window import MainWindow
from steadyclick.ui.settings_dialog import SettingsDialog


def _offenders(top: QWidget) -> list[str]:
    offenders = []
    for widget in top.findChildren(QWidget):
        if widget.objectName() == "qt_spinbox_lineedit":
            continue  # internal spin edit; the spin box itself is audited
        if isinstance(widget, (QPushButton, QCheckBox, QRadioButton)):
            if not widget.accessibleName() and not widget.text().strip():
                offenders.append(f"{type(widget).__name__}#{widget.objectName()}")
        elif isinstance(widget, QComboBox):
            if not widget.accessibleName() and not widget.currentText().strip():
                offenders.append(f"QComboBox#{widget.objectName()}")
        elif isinstance(widget, QLineEdit):
            if not (
                widget.accessibleName() or widget.placeholderText().strip() or widget.text().strip()
            ):
                offenders.append(f"QLineEdit#{widget.objectName()}")
        elif isinstance(widget, QSpinBox):
            if not widget.accessibleName():
                offenders.append(f"QSpinBox#{widget.objectName()}")
        elif isinstance(widget, QListWidget) and not widget.accessibleName():
            offenders.append(f"QListWidget#{widget.objectName()}")
    return offenders


def test_main_window_controls_have_accessible_names(qtbot, tmp_path):
    mouse = FakeMouse()
    clicker = Clicker(mouse)
    runner = MacroRunner(mouse, FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    window = MainWindow(
        AppConfig(), clicker, macro_runner=runner, macro_store=MacroStore(tmp_path / "macros.json")
    )
    qtbot.addWidget(window)
    window.show()
    QApplication.instance().processEvents()
    assert _offenders(window) == []
    runner.shutdown()
    clicker.shutdown()


def test_builder_controls_have_accessible_names(qtbot, tmp_path):
    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    dialog = MacroBuilderDialog(
        steps=[ClickStep()],
        runner=runner,
        store=MacroStore(tmp_path / "m.json"),
        pick_region=lambda: None,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    QApplication.instance().processEvents()
    assert _offenders(dialog) == []
    runner.shutdown()


def test_settings_controls_have_accessible_names(qtbot):
    dialog = SettingsDialog(HotkeyBindings())
    qtbot.addWidget(dialog)
    dialog.show()
    QApplication.instance().processEvents()
    assert _offenders(dialog) == []


def test_keyboard_spin_and_builder_delete(qtbot, tmp_path):
    mouse = FakeMouse()
    clicker = Clicker(mouse)
    runner = MacroRunner(mouse, FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    window = MainWindow(
        AppConfig(interval_ms=100),
        clicker,
        macro_runner=runner,
        macro_store=MacroStore(tmp_path / "macros.json"),
    )
    qtbot.addWidget(window)
    window.show()
    window.interval_spin.setFocus()
    before = window.interval_spin.value()
    qtbot.keyClick(window.interval_spin, Qt.Key.Key_Down)
    assert window.interval_spin.value() != before

    dialog = MacroBuilderDialog(
        steps=[ClickStep()],
        runner=runner,
        store=MacroStore(tmp_path / "m2.json"),
        pick_region=lambda: None,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.step_list.setCurrentRow(0)
    dialog.step_list.setFocus()
    QApplication.instance().processEvents()
    qtbot.keyClick(dialog.step_list, Qt.Key.Key_Delete)
    assert dialog.result_steps() == []
    runner.shutdown()
    clicker.shutdown()
