from PySide6.QtCore import Qt
from PySide6.QtGui import QValidator

from steadyclick.ui.duration_spin import DurationSpinBox


def test_displays_compact_human_durations(qtbot):
    spin = DurationSpinBox("ms")
    qtbot.addWidget(spin)
    spin.setRange(0, 60_000)
    spin.setValue(250)
    assert spin.text() == "250 ms"
    spin.setValue(1_500)
    assert spin.text() == "1.5 s"
    spin.setValue(60_000)
    assert spin.text() == "1 min"


def test_macro_delay_default_unit_is_ms_and_clamps(qtbot):
    spin = DurationSpinBox("ms")
    qtbot.addWidget(spin)
    spin.setRange(0, 60_000)

    def enter(text):
        spin.lineEdit().selectAll()
        spin.lineEdit().setText(text)
        spin.interpretText()

    enter("2 s")
    assert spin.value() == 2_000
    enter("1.5 s")
    assert spin.value() == 1_500
    enter("1 min")
    assert spin.value() == 60_000
    enter("1m 30s")  # over 60 s hard cap -> clamped
    assert spin.value() == 60_000
    enter("250")
    assert spin.value() == 250
    enter("1:30")
    assert spin.value() == 60_000


def test_stop_duration_default_unit_is_seconds_and_clamps(qtbot):
    spin = DurationSpinBox("s")
    qtbot.addWidget(spin)
    spin.setRange(1_000, 3_600_000)
    spin.setValue(60_000)
    assert spin.text() == "1 min"

    def enter(text):
        spin.lineEdit().selectAll()
        spin.lineEdit().setText(text)
        spin.interpretText()

    enter("30")
    assert spin.value() == 30_000
    enter("2 s")
    assert spin.value() == 2_000
    enter("1:30")
    assert spin.value() == 90_000
    enter("1 min 30 s")
    assert spin.value() == 90_000
    enter("500 ms")  # below minimum -> clamped
    assert spin.value() == 1_000
    enter("2 h")  # above maximum -> clamped
    assert spin.value() == 3_600_000


def test_invalid_text_reverts_to_previous_value(qtbot):
    spin = DurationSpinBox("ms")
    qtbot.addWidget(spin)
    spin.setRange(0, 60_000)
    spin.setValue(1_500)
    spin.show()
    spin.lineEdit().setFocus()
    spin.lineEdit().selectAll()
    spin.lineEdit().setText("garbage")
    spin.interpretText()
    assert spin.value() == 1_500
    assert spin.text() == "1.5 s"


def test_validator_reports_prefixes_intermediate_and_garbage_invalid(qtbot):
    spin = DurationSpinBox("ms")
    qtbot.addWidget(spin)
    assert spin.validate("2 s", 3)[0] is QValidator.State.Acceptable
    assert spin.validate("", 0)[0] is QValidator.State.Intermediate
    assert spin.validate("1m 3", 4)[0] is QValidator.State.Intermediate
    assert spin.validate("1", 1)[0] is QValidator.State.Acceptable
    assert spin.validate("garbage", 7)[0] is QValidator.State.Invalid


def test_keyboard_typing_commits_on_return(qtbot):
    spin = DurationSpinBox("s")
    qtbot.addWidget(spin)
    spin.setRange(1_000, 3_600_000)
    spin.setValue(30_000)
    spin.resize(150, 40)
    spin.show()
    spin.lineEdit().setFocus()
    spin.lineEdit().selectAll()
    qtbot.keyClicks(spin.lineEdit(), "1m 30s")
    qtbot.keyClick(spin.lineEdit(), Qt.Key.Key_Return)
    assert spin.value() == 90_000
