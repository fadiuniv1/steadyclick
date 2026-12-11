"""SteadyClick main window.

The window owns no clicking logic: it renders ClickerSnapshots and turns
user intent into Clicker calls. State text always comes from the core
snapshot, never from widget-local guesses.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from steadyclick import __version__
from steadyclick.core.clicker import Clicker, ClickerConfig
from steadyclick.core.config import AppConfig
from steadyclick.core.keyboard import create_keyboard
from steadyclick.core.macro import (
    ClickStep,
    DelayStep,
    FindColorStep,
    Macro,
    MacroRunner,
)
from steadyclick.core.mouse import create_mouse
from steadyclick.core.pixels import extract_palette
from steadyclick.core.profiles import MacroStore
from steadyclick.core.safety import (
    HARD_MAX_CLICKS,
    MAX_INTERVAL_MS,
    MIN_INTERVAL_MS,
    STEP_MS,
    clicks_per_second,
)
from steadyclick.core.screen import QtScreenCapture
from steadyclick.core.state import (
    STOP_REASON_LABELS,
    ClickerSnapshot,
    ClickerState,
    MouseButton,
)
from steadyclick.platform.windows import foreground_window, is_foreground
from steadyclick.ui.collapsible import CollapsibleSection
from steadyclick.ui.region_picker import RegionPickerDialog


class MainWindow(QMainWindow):
    config_changed = Signal(object)  # AppConfig
    settings_requested = Signal()
    quit_requested = Signal()
    tray_hide_requested = Signal()

    def __init__(
        self,
        config: AppConfig,
        clicker: Clicker,
        macro_runner: MacroRunner | None = None,
        macro_store: MacroStore | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._clicker = clicker
        self.macro_runner = macro_runner or MacroRunner(
            create_mouse(), create_keyboard(), screen=QtScreenCapture()
        )
        self.macro_store = macro_store or MacroStore()
        self._macro_steps: list = []
        self._find_palette: list = []
        self._find_palette_dirty = False
        self._base_config = config.sanitized()
        self.close_to_tray_enabled = self._base_config.close_to_tray
        self._quitting = False
        self._syncing = False

        self.setWindowTitle("SteadyClick")
        self.setMinimumSize(520, 480)
        self.resize(600, 660)
        self._build_ui()
        self.set_config(self._base_config)
        self.update_snapshot(clicker.snapshot())

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(250)
        self._elapsed_timer.timeout.connect(
            lambda: self.update_snapshot(self._clicker.snapshot(), sync_interval=False)
        )
        self._elapsed_timer.timeout.connect(self._update_macro_status)
        self._elapsed_timer.start()

    # -- construction -------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget(self, objectName="central")
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setObjectName("scrollArea")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setWidget(central)
        self.setCentralWidget(self.scroll_area)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("SteadyClick", objectName="titleLabel")
        subtitle = QLabel(
            "Clicks where your mouse rests. Stops the moment you say so.",
            objectName="subtitleLabel",
        )
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)
        self.status_pill = QLabel("Stopped", self, objectName="statusPill")
        self.status_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_pill.setProperty("clickerState", "stopped")
        self.status_pill.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        header.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        self.error_label = QLabel("", self, objectName="errorLabel")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        root.addWidget(self.error_label)

        actions = QHBoxLayout()
        self.start_stop_button = QPushButton("Start clicking", self, objectName="startStopButton")
        self.start_stop_button.setDefault(False)
        self.start_stop_button.clicked.connect(self._on_start_stop)
        self.panic_button = QPushButton("Stop now", self, objectName="panicButton")
        self.panic_button.setToolTip("Emergency stop. Releases any pressed button.")
        self.panic_button.clicked.connect(self._on_panic)
        actions.addWidget(self.start_stop_button, 2)
        actions.addWidget(self.panic_button, 1)
        root.addLayout(actions)

        root.addWidget(self._build_interval_group())
        root.addWidget(self._build_button_group())
        root.addWidget(self._build_limits_group())
        root.addWidget(self._build_stats())
        root.addWidget(self._build_advanced())

        footer = QHBoxLayout()
        self.settings_button = QPushButton("Settings", self, objectName="settingsButton")
        self.settings_button.clicked.connect(self.settings_requested.emit)
        self.about_button = QPushButton("About", self, objectName="aboutButton")
        self.about_button.clicked.connect(self.show_about)
        self.quit_button = QPushButton("Quit", self, objectName="quitButton")
        self.quit_button.clicked.connect(self.quit_requested.emit)
        footer.addWidget(self.settings_button)
        footer.addWidget(self.about_button)
        footer.addStretch(1)
        footer.addWidget(self.quit_button)
        root.addLayout(footer)

    def _build_interval_group(self) -> QWidget:
        group = QGroupBox("Click interval", self)
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        row = QHBoxLayout()
        self.interval_minus = QPushButton("−", self, objectName="intervalMinusButton")
        self.interval_minus.setFixedWidth(40)
        self.interval_minus.setMinimumHeight(36)
        self.interval_minus.setToolTip(f"Slower by {STEP_MS} ms")
        self.interval_minus.clicked.connect(lambda: self._step_interval(STEP_MS))
        self.interval_spin = QSpinBox(self, objectName="intervalSpin")
        self.interval_spin.setRange(MIN_INTERVAL_MS, MAX_INTERVAL_MS)
        self.interval_spin.setSingleStep(STEP_MS)
        self.interval_spin.setSuffix(" ms")
        self.interval_spin.setMinimumWidth(132)
        self.interval_spin.setMinimumHeight(48)
        self.interval_spin.valueChanged.connect(self._on_interval_edited)
        self.interval_plus = QPushButton("+", self, objectName="intervalPlusButton")
        self.interval_plus.setFixedWidth(40)
        self.interval_plus.setMinimumHeight(36)
        self.interval_plus.setToolTip(f"Faster by {STEP_MS} ms")
        self.interval_plus.clicked.connect(lambda: self._step_interval(-STEP_MS))
        self.cps_label = QLabel("10 clicks/sec", self, objectName="cpsLabel")
        row.addWidget(self.interval_minus)
        row.addWidget(self.interval_spin)
        row.addWidget(self.interval_plus)
        row.addWidget(self.cps_label)
        row.addStretch(1)
        layout.addLayout(row)

        self.interval_slider = QSlider(Qt.Orientation.Horizontal, self, objectName="intervalSlider")
        self.interval_slider.setRange(MIN_INTERVAL_MS, MAX_INTERVAL_MS)
        self.interval_slider.setSingleStep(STEP_MS)
        self.interval_slider.setPageStep(STEP_MS * 10)
        self._slider_down = False
        self.interval_slider.valueChanged.connect(self._on_slider_moved)
        self.interval_slider.sliderPressed.connect(lambda: setattr(self, "_slider_down", True))
        self.interval_slider.sliderReleased.connect(lambda: setattr(self, "_slider_down", False))
        self.interval_slider.sliderReleased.connect(
            lambda: self.config_changed.emit(self.config_from_widgets())
        )
        layout.addWidget(self.interval_slider)

        presets = QHBoxLayout()
        for label, value in (
            ("Slow · 500 ms", 500),
            ("Normal · 100 ms", 100),
            ("Fast · 50 ms", 50),
        ):
            btn = QPushButton(label, self, objectName="presetButton")
            btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            btn.setMinimumHeight(34)
            btn.setProperty("interval", value)
            btn.clicked.connect(lambda _checked=False, v=value: self._set_interval(v))
            presets.addWidget(btn)
            setattr(self, f"preset_{value}", btn)
        presets.addStretch(1)
        layout.addLayout(presets)
        return group

    def _build_button_group(self) -> QWidget:
        group = QGroupBox("Mouse button", self)
        row = QHBoxLayout(group)
        self._button_group = QButtonGroup(self)
        self.button_left = QRadioButton("Left", self, objectName="buttonLeft")
        self.button_right = QRadioButton("Right", self, objectName="buttonRight")
        self.button_middle = QRadioButton("Middle", self, objectName="buttonMiddle")
        for radio, btn in (
            (self.button_left, MouseButton.LEFT),
            (self.button_right, MouseButton.RIGHT),
            (self.button_middle, MouseButton.MIDDLE),
        ):
            radio.setProperty("mouseButton", btn.value)
            self._button_group.addButton(radio)
            row.addWidget(radio)
        self._button_group.buttonClicked.connect(self._on_button_choice)
        row.addStretch(1)
        return group

    def _build_limits_group(self) -> QWidget:
        group = QGroupBox("Limits", self)
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        dur_row = QHBoxLayout()
        self.duration_check = QCheckBox("Stop after", self, objectName="durationCheck")
        self.duration_spin = QSpinBox(self, objectName="durationSpin")
        self.duration_spin.setRange(1, 3600)
        self.duration_spin.setMinimumHeight(36)
        self.duration_spin.setMinimumWidth(110)
        self.duration_spin.setSuffix(" sec")
        self.duration_check.toggled.connect(self._on_limits_edited)
        self.duration_spin.valueChanged.connect(self._on_limits_edited)
        dur_row.addWidget(self.duration_check)
        dur_row.addWidget(self.duration_spin)
        dur_row.addStretch(1)
        layout.addLayout(dur_row)

        click_row = QHBoxLayout()
        self.clicks_check = QCheckBox("Stop after this many clicks", self, objectName="clicksCheck")
        self.clicks_spin = QSpinBox(self, objectName="clicksSpin")
        self.clicks_spin.setRange(1, HARD_MAX_CLICKS)
        self.clicks_spin.setMinimumHeight(36)
        self.clicks_spin.setMinimumWidth(130)
        self.clicks_check.toggled.connect(self._on_limits_edited)
        self.clicks_spin.valueChanged.connect(self._on_limits_edited)
        click_row.addWidget(self.clicks_check)
        click_row.addWidget(self.clicks_spin)
        click_row.addStretch(1)
        layout.addLayout(click_row)

        return group

    def _build_stats(self) -> QWidget:
        frame = QFrame(self, objectName="statCard")
        row = QHBoxLayout(frame)
        stats = []
        for caption, name in (
            ("Clicks this run", "clicksStat"),
            ("Elapsed", "elapsedStat"),
            ("Last stop", "lastStopStat"),
        ):
            box = QVBoxLayout()
            value = QLabel("—", self, objectName=name)
            cap = QLabel(caption, self, objectName="statCaption")
            box.addWidget(value)
            box.addWidget(cap)
            row.addLayout(box)
            row.addStretch(1)
            stats.append(value)
        self.clicks_stat, self.elapsed_stat, self.last_stop_stat = stats
        return frame

    def _build_advanced(self) -> CollapsibleSection:
        self.advanced_section = CollapsibleSection("Advanced", expanded=False, parent=self)
        section = self.advanced_section

        safety_note = QLabel(
            "Only click in apps where automation is allowed. Test in a scratch "
            "window first, and keep the emergency stop (F12) in reach.",
            self,
            objectName="sectionHint",
        )
        safety_note.setWordWrap(True)
        section.add_widget(safety_note)

        # Focus guard + jitter (moved out of the old safety group).
        section.content_layout.addWidget(self._make_focus_check())
        jitter_row = QHBoxLayout()
        jitter_label = QLabel("Timing variation (jitter)", self)
        self.jitter_spin = QSpinBox(self, objectName="jitterSpin")
        self.jitter_spin.setRange(0, 250)
        self.jitter_spin.setMinimumHeight(36)
        self.jitter_spin.setMinimumWidth(110)
        self.jitter_spin.setSuffix(" ms")
        self.jitter_spin.setToolTip("Randomly varies each interval by up to this much.")
        self.jitter_spin.valueChanged.connect(self._on_limits_edited)
        jitter_row.addWidget(jitter_label)
        jitter_row.addWidget(self.jitter_spin)
        jitter_row.addStretch(1)
        section.add_layout(jitter_row)

        hotkey_row = QWidget(self)
        hotkey_layout = QHBoxLayout(hotkey_row)
        hotkey_layout.setContentsMargins(0, 0, 0, 0)
        self.hotkey_summary = QLabel("", self, objectName="sectionHint")
        self.hotkey_summary.setWordWrap(True)
        self.edit_hotkeys_button = QPushButton("Edit hotkeys", self, objectName="editHotkeysButton")
        self.edit_hotkeys_button.setToolTip("Open Settings to remap hotkeys")
        self.edit_hotkeys_button.clicked.connect(self.settings_requested.emit)
        hotkey_layout.addWidget(self.hotkey_summary, 1)
        hotkey_layout.addWidget(self.edit_hotkeys_button)
        section.add_widget(hotkey_row)

        section.add_widget(self._build_macro_panel())
        return section

    def _make_focus_check(self) -> QCheckBox:
        self.focus_check = QCheckBox(
            "Stop when the target window loses focus", self, objectName="focusCheck"
        )
        self.focus_check.setToolTip(
            "Start with the hotkey after focusing the app you want to click in. "
            "Clicking stops as soon as that window is no longer in front."
        )
        self.focus_check.toggled.connect(self._on_limits_edited)
        return self.focus_check

    def _build_macro_panel(self) -> QWidget:
        panel = QWidget(self, objectName="macroPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(6)

        title = QLabel("Macro steps", self, objectName="sectionLabel")
        layout.addWidget(title)

        self.macro_step_list = QListWidget(self, objectName="macroStepList")
        self.macro_step_list.setMaximumHeight(110)
        self.macro_step_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.macro_step_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.macro_step_list.model().rowsMoved.connect(lambda *_a: self._macro_sync_from_list())
        layout.addWidget(self.macro_step_list)

        row = QHBoxLayout()
        self.macro_add_click = QPushButton("Add click step", self, objectName="macroAddClick")
        self.macro_add_click.setMinimumHeight(32)
        self.macro_add_click.clicked.connect(self._macro_add_click_step)
        self.macro_delay_spin = QSpinBox(self, objectName="macroDelaySpin")
        self.macro_delay_spin.setRange(0, 60_000)
        self.macro_delay_spin.setValue(250)
        self.macro_delay_spin.setSuffix(" ms")
        self.macro_delay_spin.setMinimumHeight(32)
        self.macro_delay_spin.setMinimumWidth(110)
        self.macro_add_delay = QPushButton("Add delay step", self, objectName="macroAddDelay")
        self.macro_add_delay.setMinimumHeight(32)
        self.macro_add_delay.clicked.connect(self._macro_add_delay_step)
        row.addWidget(self.macro_add_click)
        row.addWidget(self.macro_delay_spin)
        row.addWidget(self.macro_add_delay)
        row.addStretch(1)
        layout.addLayout(row)

        fixed_row = QHBoxLayout()
        fixed_label = QLabel("Fixed click:", self)
        self.macro_x_spin = QSpinBox(self, objectName="macroXSpin")
        self.macro_x_spin.setRange(0, 100_000)
        self.macro_x_spin.setPrefix("X ")
        self.macro_x_spin.setMinimumHeight(32)
        self.macro_x_spin.setMinimumWidth(100)
        self.macro_y_spin = QSpinBox(self, objectName="macroYSpin")
        self.macro_y_spin.setRange(0, 100_000)
        self.macro_y_spin.setPrefix("Y ")
        self.macro_y_spin.setMinimumHeight(32)
        self.macro_y_spin.setMinimumWidth(100)
        self.macro_cursor_button = QPushButton("From cursor", self, objectName="macroCursorButton")
        self.macro_cursor_button.setMinimumHeight(32)
        self.macro_cursor_button.clicked.connect(self._macro_use_cursor_position)
        self.macro_add_fixed_click = QPushButton(
            "Add fixed click", self, objectName="macroAddFixedClick"
        )
        self.macro_add_fixed_click.setMinimumHeight(32)
        self.macro_add_fixed_click.clicked.connect(self._macro_add_fixed_click_step)
        fixed_row.addWidget(fixed_label)
        fixed_row.addWidget(self.macro_x_spin)
        fixed_row.addWidget(self.macro_y_spin)
        fixed_row.addWidget(self.macro_cursor_button)
        fixed_row.addWidget(self.macro_add_fixed_click)
        fixed_row.addStretch(1)
        layout.addLayout(fixed_row)

        find_row = QHBoxLayout()
        self.macro_pick_object = QPushButton(
            "Pick object colors", self, objectName="macroPickObject"
        )
        self.macro_pick_object.setMinimumHeight(32)
        self.macro_pick_object.setToolTip(
            "Drag over the object on screen to capture its colors. Nothing is clicked."
        )
        self.macro_pick_object.clicked.connect(self._macro_pick_object)
        self.macro_pick_scan = QPushButton("Pick scan box", self, objectName="macroPickScan")
        self.macro_pick_scan.setMinimumHeight(32)
        self.macro_pick_scan.clicked.connect(self._macro_pick_scan_box)
        self.macro_test_scan = QPushButton("Test scan", self, objectName="macroTestScan")
        self.macro_test_scan.setMinimumHeight(32)
        self.macro_test_scan.setToolTip("Check for a match now — reports it, clicks nothing.")
        self.macro_test_scan.clicked.connect(self._macro_test_scan)
        find_row.addWidget(self.macro_pick_object)
        find_row.addWidget(self.macro_pick_scan)
        find_row.addWidget(self.macro_test_scan)
        find_row.addStretch(1)
        layout.addLayout(find_row)

        palette_row = QHBoxLayout()
        palette_label = QLabel("Palette:", self)
        self.macro_palette_row = QWidget(self, objectName="macroPaletteRow")
        self.macro_palette_layout = QHBoxLayout(self.macro_palette_row)
        self.macro_palette_layout.setContentsMargins(0, 0, 0, 0)
        self.macro_palette_layout.setSpacing(4)
        self.macro_palette_clear = QPushButton("Clear colors", self, objectName="macroPaletteClear")
        self.macro_palette_clear.setMinimumHeight(28)
        self.macro_palette_clear.clicked.connect(self._macro_clear_palette)
        palette_row.addWidget(palette_label)
        palette_row.addWidget(self.macro_palette_row, 1)
        palette_row.addWidget(self.macro_palette_clear)
        layout.addLayout(palette_row)

        scan_row = QHBoxLayout()
        scan_label = QLabel("Scan box:", self)
        self.macro_find_x_spin = self._find_spin("X", 0, 0, 100_000)
        self.macro_find_y_spin = self._find_spin("Y", 0, 0, 100_000)
        self.macro_find_w_spin = self._find_spin("W", 300, 1, 100_000)
        self.macro_find_h_spin = self._find_spin("H", 180, 1, 100_000)
        scan_row.addWidget(scan_label)
        scan_row.addWidget(self.macro_find_x_spin)
        scan_row.addWidget(self.macro_find_y_spin)
        scan_row.addWidget(self.macro_find_w_spin)
        scan_row.addWidget(self.macro_find_h_spin)
        scan_row.addStretch(1)
        layout.addLayout(scan_row)

        find_row2 = QHBoxLayout()
        tol_label = QLabel("Tolerance:", self)
        self.macro_tolerance_spin = QSpinBox(self, objectName="macroToleranceSpin")
        self.macro_tolerance_spin.setRange(0, 64)
        self.macro_tolerance_spin.setValue(5)
        self.macro_tolerance_spin.setMinimumHeight(32)
        self.macro_tolerance_spin.setMinimumWidth(80)
        self.macro_tolerance_spin.setToolTip(
            "Per-channel color tolerance (0 = exact). Higher matches more loosely."
        )
        self.macro_not_found_combo = QComboBox(self, objectName="macroNotFoundCombo")
        self.macro_not_found_combo.addItem("If no match: skip step", "skip")
        self.macro_not_found_combo.addItem("If no match: stop macro", "stop")
        self.macro_not_found_combo.setMinimumHeight(32)
        self.macro_add_find_click = QPushButton(
            "Add find-color click", self, objectName="macroAddFindClick"
        )
        self.macro_add_find_click.setMinimumHeight(32)
        self.macro_add_find_click.setToolTip(
            "Clicks the first pixel in the scan box matching any palette color."
        )
        self.macro_add_find_click.clicked.connect(self._macro_add_find_color_step)
        find_row2.addWidget(tol_label)
        find_row2.addWidget(self.macro_tolerance_spin)
        find_row2.addWidget(self.macro_not_found_combo)
        find_row2.addWidget(self.macro_add_find_click)
        find_row2.addStretch(1)
        layout.addLayout(find_row2)

        edit_row = QHBoxLayout()
        self.macro_move_up = QPushButton("Move up", self, objectName="macroMoveUp")
        self.macro_move_up.setMinimumHeight(32)
        self.macro_move_up.clicked.connect(lambda: self._macro_move_step(-1))
        self.macro_move_down = QPushButton("Move down", self, objectName="macroMoveDown")
        self.macro_move_down.setMinimumHeight(32)
        self.macro_move_down.clicked.connect(lambda: self._macro_move_step(1))
        edit_label = QLabel("Selected step:", self)
        self.macro_edit_delay_spin = QSpinBox(self, objectName="macroEditDelaySpin")
        self.macro_edit_delay_spin.setRange(0, 60_000)
        self.macro_edit_delay_spin.setSuffix(" ms")
        self.macro_edit_delay_spin.setMinimumHeight(32)
        self.macro_edit_delay_spin.setMinimumWidth(100)
        self.macro_apply_edit = QPushButton("Apply edit", self, objectName="macroApplyEdit")
        self.macro_apply_edit.setMinimumHeight(32)
        self.macro_apply_edit.clicked.connect(self._macro_apply_edit)
        edit_row.addWidget(self.macro_move_up)
        edit_row.addWidget(self.macro_move_down)
        edit_row.addWidget(edit_label)
        edit_row.addWidget(self.macro_edit_delay_spin)
        edit_row.addWidget(self.macro_apply_edit)
        edit_row.addStretch(1)
        layout.addLayout(edit_row)
        self.macro_step_list.currentItemChanged.connect(
            lambda *_a: self._macro_on_selection_changed()
        )

        row2 = QHBoxLayout()
        self.macro_remove_step = QPushButton("Remove selected", self, objectName="macroRemoveStep")
        self.macro_remove_step.setMinimumHeight(32)
        self.macro_remove_step.clicked.connect(self._macro_remove_step)
        self.macro_clear = QPushButton("Clear", self, objectName="macroClear")
        self.macro_clear.setMinimumHeight(32)
        self.macro_clear.clicked.connect(self._macro_clear_steps)
        loops_label = QLabel("Repeat", self)
        self.macro_loops_spin = QSpinBox(self, objectName="macroLoopsSpin")
        self.macro_loops_spin.setRange(1, 1000)
        self.macro_loops_spin.setMinimumHeight(32)
        self.macro_loops_spin.setMinimumWidth(80)
        row2.addWidget(self.macro_remove_step)
        row2.addWidget(self.macro_clear)
        row2.addWidget(loops_label)
        row2.addWidget(self.macro_loops_spin)
        row2.addStretch(1)
        layout.addLayout(row2)

        row3 = QHBoxLayout()
        self.macro_run_button = QPushButton("Run macro", self, objectName="macroRunButton")
        self.macro_run_button.setMinimumHeight(36)
        self.macro_run_button.clicked.connect(self._on_macro_run)
        self.macro_stop_button = QPushButton("Stop macro", self, objectName="macroStopButton")
        self.macro_stop_button.setMinimumHeight(36)
        self.macro_stop_button.clicked.connect(self._on_macro_stop)
        row3.addWidget(self.macro_run_button)
        row3.addWidget(self.macro_stop_button)
        row3.addStretch(1)
        layout.addLayout(row3)

        profile_row = QHBoxLayout()
        self.macro_name_edit = QLineEdit(self, objectName="macroNameEdit")
        self.macro_name_edit.setPlaceholderText("Profile name")
        self.macro_name_edit.setMinimumHeight(32)
        self.macro_save_button = QPushButton("Save profile", self, objectName="macroSaveButton")
        self.macro_save_button.setMinimumHeight(32)
        self.macro_save_button.clicked.connect(self._macro_save_profile)
        self.macro_profile_combo = QComboBox(self, objectName="macroProfileCombo")
        self.macro_profile_combo.setMinimumHeight(32)
        self.macro_profile_combo.setMinimumWidth(130)
        self.macro_load_button = QPushButton("Load", self, objectName="macroLoadButton")
        self.macro_load_button.setMinimumHeight(32)
        self.macro_load_button.clicked.connect(self._macro_load_profile)
        self.macro_delete_button = QPushButton(
            "Delete profile", self, objectName="macroDeleteButton"
        )
        self.macro_delete_button.setMinimumHeight(32)
        self.macro_delete_button.clicked.connect(self._macro_delete_profile)
        profile_row.addWidget(self.macro_name_edit)
        profile_row.addWidget(self.macro_save_button)
        profile_row.addWidget(self.macro_profile_combo)
        profile_row.addWidget(self.macro_load_button)
        profile_row.addWidget(self.macro_delete_button)
        layout.addLayout(profile_row)

        self.macro_status_label = QLabel("", self, objectName="sectionHint")
        self.macro_status_label.setWordWrap(True)
        layout.addWidget(self.macro_status_label)
        self._macro_refresh_profiles()
        self._macro_refresh_palette_swatches()
        self._macro_on_selection_changed()
        if self.macro_store.load_errors:
            self.macro_status_label.setText(" ".join(self.macro_store.load_errors))
        return panel

    # -- macro panel actions ----------------------------------------------------------
    def macro_steps(self) -> tuple:
        return tuple(self._macro_steps)

    def _macro_refresh_list(self, select_row: int | None = None) -> None:
        self.macro_step_list.clear()
        for step in self._macro_steps:
            item = QListWidgetItem(step.describe())
            item.setData(Qt.ItemDataRole.UserRole, step)
            self.macro_step_list.addItem(item)
        if select_row is not None and 0 <= select_row < len(self._macro_steps):
            self.macro_step_list.setCurrentRow(select_row)
        self._macro_on_selection_changed()

    def _macro_sync_from_list(self) -> None:
        """Adopt the visible list order after a drag-and-drop move."""
        steps = []
        for row in range(self.macro_step_list.count()):
            step = self.macro_step_list.item(row).data(Qt.ItemDataRole.UserRole)
            if step is None:
                return  # unexpected item without a step; keep current order
            steps.append(step)
        if len(steps) == len(self._macro_steps):
            self._macro_steps = steps
        self._macro_on_selection_changed()

    def _selected_step_index(self) -> int:
        row = self.macro_step_list.currentRow()
        return row if 0 <= row < len(self._macro_steps) else -1

    def _macro_on_selection_changed(self) -> None:
        if not hasattr(self, "macro_apply_edit"):
            return
        index = self._selected_step_index()
        step = self._macro_steps[index] if index >= 0 else None
        self.macro_apply_edit.setEnabled(isinstance(step, (ClickStep, DelayStep, FindColorStep)))
        self.macro_move_up.setEnabled(index > 0)
        self.macro_move_down.setEnabled(0 <= index < len(self._macro_steps) - 1)
        self.macro_remove_step.setEnabled(step is not None)
        if isinstance(step, DelayStep):
            self.macro_edit_delay_spin.setValue(step.ms)
        if isinstance(step, FindColorStep):
            self._load_find_color_controls(step)

    def _macro_move_step(self, delta: int) -> None:
        index = self._selected_step_index()
        target = index + delta
        if index < 0 or not (0 <= target < len(self._macro_steps)):
            return
        self._macro_steps[index], self._macro_steps[target] = (
            self._macro_steps[target],
            self._macro_steps[index],
        )
        self._macro_refresh_list(select_row=target)

    def _macro_apply_edit(self) -> None:
        index = self._selected_step_index()
        if index < 0:
            return
        step = self._macro_steps[index]
        if isinstance(step, DelayStep):
            self._macro_steps[index] = replace(step, ms=self.macro_edit_delay_spin.value())
        elif isinstance(step, FindColorStep):
            if self._find_palette_dirty and not self._find_palette:
                self.macro_status_label.setText(
                    "Palette is empty — capture colors first, edit cancelled."
                )
                return
            palette = tuple(self._find_palette) if self._find_palette_dirty else step.palette
            self._macro_steps[index] = replace(
                step,
                button=self._selected_button(),
                region=self._find_region(),
                palette=palette,
                tolerance=self.macro_tolerance_spin.value(),
                on_not_found=str(self.macro_not_found_combo.currentData()),
            )
            self._find_palette_dirty = False
        elif isinstance(step, ClickStep):
            button = MouseButton.LEFT
            checked = self._button_group.checkedButton()
            if checked is not None:
                button = MouseButton.from_value(checked.property("mouseButton"))
            self._macro_steps[index] = replace(step, button=button)
        self._macro_refresh_list(select_row=index)

    def _macro_refresh_profiles(self, select_name: str | None = None) -> None:
        self.macro_profile_combo.clear()
        self.macro_profile_combo.addItems(self.macro_store.list_names())
        if select_name:
            index = self.macro_profile_combo.findText(select_name)
            if index >= 0:
                self.macro_profile_combo.setCurrentIndex(index)

    def _macro_save_profile(self) -> None:
        name = self.macro_name_edit.text().strip()
        if not name:
            self.macro_status_label.setText("Give the macro a name to save it as a profile.")
            return
        if not self._macro_steps:
            self.macro_status_label.setText("Add at least one step before saving.")
            return
        macro = Macro(name, steps=tuple(self._macro_steps), loops=self.macro_loops_spin.value())
        self.macro_store.save(macro)
        self._macro_refresh_profiles(select_name=name)
        self.macro_status_label.setText(f"Saved profile '{name}'.")

    def _macro_load_profile(self) -> None:
        name = self.macro_profile_combo.currentText()
        macro = self.macro_store.get(name) if name else None
        if macro is None:
            self.macro_status_label.setText("No profile selected to load.")
            return
        self._macro_steps = list(macro.steps)
        self.macro_loops_spin.setValue(macro.loops)
        self.macro_name_edit.setText(macro.name)
        self._macro_refresh_list()
        self.macro_status_label.setText(
            f"Loaded profile '{macro.name}'. Press Run macro to play it."
        )

    def _macro_delete_profile(self) -> None:
        name = self.macro_profile_combo.currentText()
        if name and self.macro_store.delete(name):
            self._macro_refresh_profiles()
            self.macro_status_label.setText(f"Deleted profile '{name}'.")
        else:
            self.macro_status_label.setText("No profile selected to delete.")

    def _selected_button(self) -> MouseButton:
        checked = self._button_group.checkedButton()
        if checked is None:
            return MouseButton.LEFT
        return MouseButton.from_value(checked.property("mouseButton"))

    def _macro_add_click_step(self) -> None:
        self._macro_steps.append(ClickStep(self._selected_button()))
        self._macro_refresh_list(select_row=len(self._macro_steps) - 1)

    def _macro_add_fixed_click_step(self) -> None:
        step = ClickStep(
            self._selected_button(), x=self.macro_x_spin.value(), y=self.macro_y_spin.value()
        )
        self._macro_steps.append(step)
        self._macro_refresh_list(select_row=len(self._macro_steps) - 1)

    def _macro_use_cursor_position(self) -> None:
        x, y = self.macro_runner.mouse_position()
        self.macro_x_spin.setValue(x)
        self.macro_y_spin.setValue(y)

    def _find_spin(self, prefix: str, value: int, lo: int, hi: int) -> QSpinBox:
        spin = QSpinBox(self)
        spin.setObjectName(f"macroFind{prefix}Spin")
        spin.setRange(lo, hi)
        spin.setValue(value)
        spin.setPrefix(f"{prefix} ")
        spin.setMinimumHeight(32)
        spin.setMinimumWidth(92)
        return spin

    def _find_region(self) -> tuple[int, int, int, int]:
        return (
            self.macro_find_x_spin.value(),
            self.macro_find_y_spin.value(),
            self.macro_find_w_spin.value(),
            self.macro_find_h_spin.value(),
        )

    def _pick_region(self) -> tuple[int, int, int, int] | None:
        dialog = RegionPickerDialog(parent=self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            return dialog.result_region()
        return None

    def _macro_pick_object(self) -> None:
        region = self._pick_region()
        if region is None:
            return
        try:
            frame = self.macro_runner.capture_region(region)
        except Exception as exc:
            self.macro_status_label.setText(f"Capture failed: {exc}")
            return
        palette = list(extract_palette(frame))
        if not palette:
            self.macro_status_label.setText("No colors found in that region.")
            return
        self._find_palette = palette
        self._find_palette_dirty = True
        self._macro_refresh_palette_swatches()
        self.macro_status_label.setText(
            f"Captured {len(palette)} colors. Pick a scan box, "
            "then Add find-color click. (Click a swatch to remove a color.)"
        )

    def _macro_pick_scan_box(self) -> None:
        region = self._pick_region()
        if region is None:
            return
        x, y, w, h = region
        self.macro_find_x_spin.setValue(x)
        self.macro_find_y_spin.setValue(y)
        self.macro_find_w_spin.setValue(w)
        self.macro_find_h_spin.setValue(h)

    def _macro_refresh_palette_swatches(self) -> None:
        if not hasattr(self, "macro_palette_layout"):
            return
        layout = self.macro_palette_layout
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Hide + detach now: deleteLater alone leaves the old
                # widget painted over the new swatches until deletion runs.
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        if not self._find_palette:
            empty = QLabel("(none captured)", self.macro_palette_row)
            empty.setObjectName("sectionHint")
            layout.addWidget(empty)
            return
        for index, (r, g, b) in enumerate(self._find_palette):
            swatch = QPushButton("", self.macro_palette_row)
            swatch.setFixedSize(22, 22)
            swatch.setStyleSheet(f"background-color: rgb({r},{g},{b}); border: 1px solid #5F6B68;")
            swatch.setToolTip(f"rgb({r}, {g}, {b}) — click to remove")
            swatch.clicked.connect(
                lambda _checked=False, i=index: self._macro_remove_palette_color(i)
            )
            layout.addWidget(swatch)
        layout.addStretch(1)

    def _macro_remove_palette_color(self, index: int) -> None:
        if 0 <= index < len(self._find_palette):
            del self._find_palette[index]
            self._find_palette_dirty = True
            self._macro_refresh_palette_swatches()

    def _macro_clear_palette(self) -> None:
        self._find_palette = []
        self._find_palette_dirty = True
        self._macro_refresh_palette_swatches()

    def _load_find_color_controls(self, step: FindColorStep) -> None:
        x, y, w, h = step.region
        self.macro_find_x_spin.setValue(x)
        self.macro_find_y_spin.setValue(y)
        self.macro_find_w_spin.setValue(w)
        self.macro_find_h_spin.setValue(h)
        self.macro_tolerance_spin.setValue(step.tolerance)
        index = self.macro_not_found_combo.findData(step.on_not_found)
        if index >= 0:
            self.macro_not_found_combo.setCurrentIndex(index)
        if not self._find_palette_dirty:
            self._find_palette = list(step.palette)
            self._macro_refresh_palette_swatches()

    def _macro_add_find_color_step(self) -> None:
        if not self._find_palette:
            self.macro_status_label.setText("Capture object colors first (Pick object colors).")
            return
        step = FindColorStep(
            button=self._selected_button(),
            region=self._find_region(),
            palette=tuple(self._find_palette),
            tolerance=self.macro_tolerance_spin.value(),
            on_not_found=str(self.macro_not_found_combo.currentData()),
        )
        self._macro_steps.append(step)
        self._find_palette_dirty = False
        self._macro_refresh_list(select_row=len(self._macro_steps) - 1)

    def _macro_test_scan(self) -> None:
        if not self._find_palette:
            self.macro_status_label.setText("Capture object colors first (Pick object colors).")
            return
        try:
            match = self.macro_runner.find_color_match(
                self._find_region(),
                tuple(self._find_palette),
                self.macro_tolerance_spin.value(),
            )
        except Exception as exc:
            self.macro_status_label.setText(f"Test scan failed: {exc}")
            return
        if match is None:
            self.macro_status_label.setText("No match in the scan box — nothing was clicked.")
        else:
            self.macro_status_label.setText(
                f"Match found at ({match[0]}, {match[1]}) — nothing was clicked."
            )

    def _macro_add_delay_step(self) -> None:
        self._macro_steps.append(DelayStep(self.macro_delay_spin.value()))
        self._macro_refresh_list(select_row=len(self._macro_steps) - 1)

    def _macro_remove_step(self) -> None:
        row = self.macro_step_list.currentRow()
        if 0 <= row < len(self._macro_steps):
            del self._macro_steps[row]
            select = min(row, len(self._macro_steps) - 1) if self._macro_steps else None
            self._macro_refresh_list(select_row=select)

    def _macro_clear_steps(self) -> None:
        self._macro_steps.clear()
        self._macro_refresh_list()

    def _on_macro_run(self) -> None:
        if not self._macro_steps:
            self.macro_status_label.setText("Add at least one step first.")
            return
        macro = Macro(
            "Untitled macro",
            steps=tuple(self._macro_steps),
            loops=self.macro_loops_spin.value(),
        )
        if not self.macro_runner.start(macro):
            self.macro_status_label.setText("Macro already running.")
            return
        self._update_macro_status()

    def _on_macro_stop(self) -> None:
        self.macro_runner.stop()
        self._update_macro_status()

    def _update_macro_status(self) -> None:
        if not hasattr(self, "macro_status_label"):
            return
        snap = self.macro_runner.snapshot()
        running = snap.is_running
        self.macro_run_button.setEnabled(not running)
        self.macro_stop_button.setEnabled(running)
        if running:
            total = max(1, len(self._macro_steps))
            index = min(snap.step_index + 1, total)
            self.macro_status_label.setText(
                f"Running: step {index} of {total}, "
                f"loop {snap.loops_done + 1}, {snap.steps_done} steps done."
            )
        elif snap.state.value == "error":
            self.macro_status_label.setText(f"Macro stopped: {snap.last_error}")
        elif snap.steps_done:
            self.macro_status_label.setText(
                f"Macro finished: {snap.steps_done} steps "
                f"({STOP_REASON_LABELS.get(snap.last_stop_reason, '')})."
            )

    # -- config <-> widgets ---------------------------------------------------------
    def set_config(self, config: AppConfig) -> None:
        config = config.sanitized()
        self._base_config = config
        self.close_to_tray_enabled = config.close_to_tray
        self._syncing = True
        try:
            self.interval_spin.setValue(config.interval_ms)
            self.interval_slider.setValue(config.interval_ms)
            self._update_cps(config.interval_ms)
            target = {
                MouseButton.LEFT: self.button_left,
                MouseButton.RIGHT: self.button_right,
                MouseButton.MIDDLE: self.button_middle,
            }[config.button]
            target.setChecked(True)
            self.duration_check.setChecked(config.max_duration_ms is not None)
            self.duration_spin.setValue(max(1, (config.max_duration_ms or 60_000) // 1000))
            self.clicks_check.setChecked(config.max_clicks is not None)
            self.clicks_spin.setValue(config.max_clicks or 1000)
            self.focus_check.setChecked(config.stop_when_unfocused)
            self.jitter_spin.setValue(config.jitter_ms)
        finally:
            self._syncing = False
        self._update_hotkey_summary(config.hotkeys)

    def config_from_widgets(self) -> AppConfig:
        button = MouseButton.LEFT
        for radio in self._button_group.buttons():
            if radio.isChecked():
                button = MouseButton.from_value(radio.property("mouseButton"))
        cfg = replace(
            self._base_config,
            interval_ms=self.interval_spin.value(),
            button=button,
            max_duration_ms=(
                self.duration_spin.value() * 1000 if self.duration_check.isChecked() else None
            ),
            max_clicks=(self.clicks_spin.value() if self.clicks_check.isChecked() else None),
            stop_when_unfocused=self.focus_check.isChecked(),
            jitter_ms=self.jitter_spin.value(),
        )
        return cfg.sanitized()

    def _clicker_config(self) -> ClickerConfig:
        cfg = self.config_from_widgets()
        return ClickerConfig(
            interval_ms=cfg.interval_ms,
            button=cfg.button,
            max_clicks=cfg.max_clicks,
            max_duration_ms=cfg.max_duration_ms,
            jitter_ms=cfg.jitter_ms,
            stop_when_unfocused=cfg.stop_when_unfocused,
        )

    def _target_checker(self):
        if not self.focus_check.isChecked():
            return None
        hwnd = foreground_window()
        if not hwnd or hwnd == int(self.winId()):
            return None
        return lambda: is_foreground(hwnd)

        # (checker captured above; see start path)

    def _update_hotkey_summary(self, bindings) -> None:
        self.hotkey_summary.setText(
            f"Hotkeys:  {bindings.toggle} start/stop  ·  {bindings.panic} stop now  ·  "
            f"{bindings.slower} slower  ·  {bindings.faster} faster  ·  "
            f"{bindings.reset} reset speed  ·  {bindings.quit} quit"
        )

    def set_hotkey_bindings(self, bindings) -> None:
        self._base_config = replace(self._base_config, hotkeys=bindings)
        self._update_hotkey_summary(bindings)

    # -- widget events ----------------------------------------------------------------
    def _update_cps(self, interval_ms: int) -> None:
        cps = clicks_per_second(interval_ms)
        text = f"{cps:g} clicks/sec"
        self.cps_label.setText(text)

    def _on_interval_edited(self, value: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.interval_slider.setValue(value)
        self._syncing = False
        self._update_cps(value)
        self._push_live_config()
        self.config_changed.emit(self.config_from_widgets())

    def _on_slider_moved(self, value: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.interval_spin.setValue(value)
        self._syncing = False
        self._update_cps(value)
        self._push_live_config()

    def _step_interval(self, delta_ms: int) -> None:
        self._set_interval(self.interval_spin.value() + delta_ms)

    def _set_interval(self, value: int) -> None:
        self.interval_spin.setValue(max(MIN_INTERVAL_MS, min(MAX_INTERVAL_MS, value)))

    def _on_button_choice(self, _radio=None) -> None:
        if self._syncing:
            return
        cfg = self.config_from_widgets()
        self._clicker.set_button(cfg.button)
        self.config_changed.emit(cfg)

    def _on_limits_edited(self, *_args) -> None:
        if self._syncing:
            return
        self.duration_spin.setEnabled(self.duration_check.isChecked())
        self.clicks_spin.setEnabled(self.clicks_check.isChecked())
        self._push_live_config()
        self.config_changed.emit(self.config_from_widgets())

    def _push_live_config(self) -> None:
        if self._clicker.snapshot().is_running:
            self._clicker.apply_config(self._clicker_config())

    # -- actions ------------------------------------------------------------------------
    def _on_start_stop(self) -> None:
        snap = self._clicker.snapshot()
        if snap.is_running:
            self._clicker.stop()
            return
        self._clicker.start(self._clicker_config(), target_checker=self._target_checker())

    def _on_panic(self) -> None:
        self._clicker.panic_stop()
        self.macro_runner.panic_stop()
        self._update_macro_status()

    def show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    def clear_error(self) -> None:
        self.error_label.clear()
        self.error_label.hide()

    def prepare_to_quit(self) -> None:
        self._quitting = True

    @property
    def quitting(self) -> bool:
        return self._quitting

    # -- snapshot rendering ---------------------------------------------------------------
    def update_snapshot(self, snap: ClickerSnapshot, *, sync_interval: bool = True) -> None:
        state_text = {
            ClickerState.STOPPED: "Stopped",
            ClickerState.RUNNING: "Running",
            ClickerState.STOPPING: "Stopping…",
            ClickerState.ERROR: "Stopped — error",
        }[snap.state]
        self.status_pill.setText(state_text)
        self.status_pill.setProperty("clickerState", snap.state.value)
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

        self.start_stop_button.setText("Stop clicking" if snap.is_running else "Start clicking")
        self.clicks_stat.setText(f"{snap.clicks_this_run:,}")
        seconds = snap.elapsed_ms / 1000.0
        self.elapsed_stat.setText(f"{seconds:.1f} s" if snap.elapsed_ms else "—")
        self.last_stop_stat.setText(STOP_REASON_LABELS.get(snap.last_stop_reason, "—"))

        if snap.state is ClickerState.ERROR and snap.last_error:
            self.show_error(f"Clicking stopped: {snap.last_error}")
        elif snap.state is ClickerState.RUNNING:
            self.clear_error()

        if (
            sync_interval
            and not getattr(self, "_slider_down", False)
            and snap.interval_ms != self.interval_spin.value()
        ):
            self._syncing = True
            try:
                self.interval_spin.setValue(snap.interval_ms)
                self.interval_slider.setValue(snap.interval_ms)
                self._update_cps(snap.interval_ms)
            finally:
                self._syncing = False

    # -- misc -------------------------------------------------------------------------------
    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "About SteadyClick",
            f"<b>SteadyClick {__version__}</b><br><br>"
            "A small, safe desktop autoclicker. It clicks at your mouse "
            "position, stops instantly on the emergency-stop hotkey, and "
            "never starts by itself.<br><br>"
            "Use it only in apps and services where automation is allowed, "
            "and check those apps' rules first. No data leaves your computer; "
            "there is no account and no telemetry.<br><br>"
            "Licensed under the MIT License.",
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self.close_to_tray_enabled and not self._quitting:
            event.ignore()
            self.hide()
            self.tray_hide_requested.emit()
            return
        super().closeEvent(event)
