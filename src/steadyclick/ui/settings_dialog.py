"""Settings: hotkeys, appearance, and window behaviour."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from steadyclick.core.hotkeys import HotkeyBindings
from steadyclick.ui.hotkey_editor import HotkeyLineEdit

ACTIONS = (
    ("toggle", "Start / stop clicking"),
    ("panic", "Emergency stop"),
    ("macro_run", "Run macro"),
    ("macro_stop", "Stop macro"),
    ("slower", "Slower (+10 ms)"),
    ("faster", "Faster (−10 ms)"),
    ("reset", "Reset speed"),
    ("quit", "Quit SteadyClick"),
)


class SettingsDialog(QDialog):
    def __init__(
        self,
        bindings: HotkeyBindings,
        theme: str = "system",
        close_to_tray: bool = False,
        parent=None,
        text_scale_percent: int = 100,
        density: str = "comfortable",
        font_family: str = "atkinson",
        click_feedback: bool = True,
        reduce_motion: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("SteadyClick settings")
        self.setModal(True)
        self.setMinimumWidth(520)

        self._edits: dict[str, HotkeyLineEdit] = {}
        self._record_buttons: dict[str, QPushButton] = {}

        root = QVBoxLayout(self)
        self.tabs = QTabWidget(self, objectName="settingsTabs")
        self.hotkeys_page = QWidget(self)
        hotkeys_layout = QVBoxLayout(self.hotkeys_page)
        self.appearance_page = QWidget(self)
        appearance_layout = QVBoxLayout(self.appearance_page)
        self.behavior_page = QWidget(self)
        behavior_layout = QVBoxLayout(self.behavior_page)
        self.tabs.addTab(self.hotkeys_page, "Hotkeys")
        self.tabs.addTab(self.appearance_page, "Appearance")
        self.tabs.addTab(self.behavior_page, "Behavior")
        hotkeys_guidance = QLabel(
            "Choose a key combination for each action. SteadyClick checks for duplicates before anything is applied.",
            self,
        )
        hotkeys_guidance.setObjectName("hotkeysPageGuidance")
        hotkeys_guidance.setWordWrap(True)
        hotkeys_layout.addWidget(hotkeys_guidance)
        appearance_guidance = QLabel("Theme, text size, density, and font.", self)
        appearance_guidance.setObjectName("appearancePageGuidance")
        appearance_layout.addWidget(appearance_guidance)
        behavior_guidance = QLabel("Tray behavior, click feedback, and motion.", self)
        behavior_guidance.setObjectName("behaviorPageGuidance")
        behavior_layout.addWidget(behavior_guidance)
        root.addWidget(self.tabs)

        form = QFormLayout()
        for action, label in ACTIONS:
            row = QWidget(self)
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            edit = HotkeyLineEdit(getattr(bindings, action), self)
            edit.setMinimumWidth(200)
            capture = QPushButton("Capture", self)
            capture.setCheckable(True)
            capture.setAccessibleName(f"Capture {label} hotkey")
            capture.setToolTip(f"Capture a new hotkey for {label}")
            capture.clicked.connect(lambda _checked=False, e=edit: e.start_recording())
            edit.recording_changed.connect(lambda recording, b=capture: b.setChecked(recording))
            edit.captured.connect(lambda _spec: self._validate())
            layout.addWidget(edit, 1)
            layout.addWidget(capture)
            form.addRow(label, row)
            self._edits[action] = edit
            self._record_buttons[action] = capture
        hotkeys_layout.addLayout(form)

        self.validation_label = QLabel("", self)
        self.validation_label.setWordWrap(True)
        hotkeys_layout.addWidget(self.validation_label)

        self.theme_combo = QComboBox(objectName="themeCombo", parent=self)
        for label, value in (
            ("Follow system", "system"),
            ("Light", "light"),
            ("Dark", "dark"),
            ("High contrast", "contrast"),
        ):
            self.theme_combo.addItem(label, value)
        index = self.theme_combo.findData(theme)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
        self.text_scale_combo = QComboBox(objectName="textScaleCombo", parent=self)
        for percent in (90, 100, 115, 130, 150):
            self.text_scale_combo.addItem(f"{percent}%", percent)
        scale_index = self.text_scale_combo.findData(int(text_scale_percent))
        if scale_index >= 0:
            self.text_scale_combo.setCurrentIndex(scale_index)
        self.density_combo = QComboBox(objectName="densityCombo", parent=self)
        self.density_combo.addItem("Comfortable", "comfortable")
        self.density_combo.addItem("Compact", "compact")
        density_index = self.density_combo.findData(density)
        if density_index >= 0:
            self.density_combo.setCurrentIndex(density_index)
        self.font_combo = QComboBox(objectName="fontCombo", parent=self)
        self.font_combo.addItem("Atkinson Hyperlegible (bundled)", "atkinson")
        self.font_combo.addItem("System default", "system")
        font_index = self.font_combo.findData(font_family)
        if font_index >= 0:
            self.font_combo.setCurrentIndex(font_index)
        form2 = QFormLayout()
        form2.addRow("Appearance", self.theme_combo)
        form2.addRow("Text size", self.text_scale_combo)
        form2.addRow("Density", self.density_combo)
        form2.addRow("Font", self.font_combo)
        appearance_layout.addLayout(form2)

        self.close_to_tray_check = QCheckBox(
            "Keep running in the tray when the window is closed",
            objectName="closeToTrayCheck",
            parent=self,
        )
        self.close_to_tray_check.setChecked(close_to_tray)
        behavior_layout.addWidget(self.close_to_tray_check)
        behavior_layout.addStretch(1)

        self.click_feedback_check = QCheckBox(
            "Show a pulse ring where clicks land",
            objectName="clickFeedbackCheck",
            parent=self,
        )
        self.click_feedback_check.setChecked(click_feedback)
        behavior_layout.addWidget(self.click_feedback_check)
        self.reduce_motion_check = QCheckBox(
            "Reduce motion (disable pulse/animation)",
            objectName="reduceMotionCheck",
            parent=self,
        )
        self.reduce_motion_check.setChecked(reduce_motion)
        behavior_layout.addWidget(self.reduce_motion_check)

        reset_button = QPushButton("Reset hotkeys and settings to defaults", self)
        reset_button.clicked.connect(self._reset_defaults)
        root.addWidget(reset_button)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok, parent=self
        )
        buttons.accepted.connect(self._try_accept)
        buttons.rejected.connect(self.reject)
        self._ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        root.addWidget(buttons)

        self._validate()

    # -- public accessors -------------------------------------------------------------
    def bindings(self) -> HotkeyBindings:
        return HotkeyBindings(**{action: edit.value() for action, edit in self._edits.items()})

    def theme(self) -> str:
        return str(self.theme_combo.currentData())

    def close_to_tray(self) -> bool:
        return self.close_to_tray_check.isChecked()

    def text_scale_percent(self) -> int:
        return int(self.text_scale_combo.currentData())

    def density(self) -> str:
        return str(self.density_combo.currentData())

    def font_family(self) -> str:
        return str(self.font_combo.currentData())

    def click_feedback(self) -> bool:
        return self.click_feedback_check.isChecked()

    def reduce_motion(self) -> bool:
        return self.reduce_motion_check.isChecked()

    # -- internals ----------------------------------------------------------------------
    def _reset_defaults(self) -> None:
        defaults = HotkeyBindings()
        for action, edit in self._edits.items():
            edit.set_value(getattr(defaults, action))
        self.theme_combo.setCurrentIndex(0)
        self.text_scale_combo.setCurrentIndex(self.text_scale_combo.findData(100))
        self.density_combo.setCurrentIndex(0)
        self.font_combo.setCurrentIndex(0)
        self.click_feedback_check.setChecked(True)
        self.reduce_motion_check.setChecked(False)
        self.close_to_tray_check.setChecked(False)
        self._validate()

    def _validate(self) -> None:
        values = {action: edit.value() for action, edit in self._edits.items()}
        seen: dict[str, str] = {}
        problem = ""
        for action, label in ACTIONS:
            spec = values[action]
            if not spec:
                problem = f"“{label}” has no hotkey assigned. Capture one or reset to defaults."
                break
            if spec in seen:
                problem = f"{spec} is used for both “{seen[spec]}” and “{label}”."
                break
            seen[spec] = label
        self.validation_label.setText(problem)
        self.validation_label.setVisible(bool(problem))
        self._ok_button.setEnabled(not problem)

    def _try_accept(self) -> None:
        try:
            self.bindings().validate()
        except ValueError as exc:
            self.validation_label.setText(str(exc))
            self.validation_label.show()
            return
        self.accept()
