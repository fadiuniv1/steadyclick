"""SteadyClick main window.

The window owns no clicking logic: it renders ClickerSnapshots and turns
user intent into Clicker calls. State text always comes from the core
snapshot, never from widget-local guesses.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QCloseEvent, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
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
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from steadyclick import __version__
from steadyclick.core.clicker import Clicker, ClickerConfig
from steadyclick.core.config import AppConfig
from steadyclick.core.durations import format_duration_ms
from steadyclick.core.keyboard import create_keyboard
from steadyclick.core.macro import (
    ChordStep,
    DelayStep,
    Macro,
    MacroRunner,
)
from steadyclick.core.mouse import create_mouse
from steadyclick.core.profiles import MacroStore
from steadyclick.core.recording import Recorder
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
from steadyclick.platform.windows import (
    foreground_process_name,
    foreground_window,
    is_foreground,
)
from steadyclick.ui.click_feedback import ClickPulse
from steadyclick.ui.collapsible import CollapsibleSection
from steadyclick.ui.duration_spin import DurationSpinBox
from steadyclick.ui.macro_builder import MacroBuilderDialog
from steadyclick.ui.recording_pill import RecordingPill
from steadyclick.ui.region_picker import RegionPickerDialog
from steadyclick.ui.theme import resolve_dark, theme_tokens

MIN_WINDOW_WIDTH = 480
MIN_WINDOW_HEIGHT = 420


def clamped_window_geometry(x, y, w, h, screens):
    """Clamp saved window geometry to minimums and current screens.

    Returns (x, y, w, h) when the rect intersects at least one
    screen (or no screen list is given), else None so the caller
    falls back to defaults. Width/height are raised to the
    window minimums; position is clamped to ±10000.
    """

    def _int(value, default):
        return (
            int(value)
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            else default
        )

    w = max(MIN_WINDOW_WIDTH, min(10_000, _int(w, 560)))
    h = max(MIN_WINDOW_HEIGHT, min(10_000, _int(h, 600)))
    x = max(-10_000, min(10_000, _int(x, 0)))
    y = max(-10_000, min(10_000, _int(y, 0)))
    if screens:
        intersects = any(
            x < sx + sw and x + w > sx and y < sy + sh and y + h > sy for sx, sy, sw, sh in screens
        )
        if not intersects:
            return None
    return (x, y, w, h)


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
        recorder=None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._clicker = clicker
        self.macro_store = macro_store or MacroStore()
        self.macro_runner = macro_runner or MacroRunner(
            create_mouse(),
            create_keyboard(),
            screen=QtScreenCapture(),
            templates_dir=self.macro_store.path.parent / "templates",
        )
        self._macro_steps: list = []
        self._find_palette: list = []
        self._find_palette_dirty = False
        self._builder_dialog = None
        self._steps_clipboard: list = []
        self._recorder = recorder or Recorder(
            excluded_apps=config.excluded_apps,
            foreground_app=foreground_process_name,
        )
        self._pill = RecordingPill(self)
        self._pill.stop_requested.connect(lambda: self._finish_recording(discard=False))
        self._pill.discard_requested.connect(lambda: self._finish_recording(discard=True))
        self._trial_restore = None
        self._trial_was_running = False
        self._last_seen_clicks = 0
        self._base_config = config.sanitized()
        self.close_to_tray_enabled = self._base_config.close_to_tray
        self._quitting = False
        self._syncing = False

        self.setWindowTitle("SteadyClick")
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.resize(560, 600)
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
        self.click_pulse = ClickPulse(self)
        self.click_pulse.configure(
            self._base_config.click_feedback, self._base_config.reduce_motion
        )
        root_widget = QWidget(self, objectName="central")
        root = QVBoxLayout(root_widget)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sticky header (title + status always visible).
        header_box = QWidget(root_widget)
        header = QHBoxLayout(header_box)
        header.setContentsMargins(16, 12, 16, 6)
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
        root.addWidget(header_box)

        # Tabbed pages: Autoclicker (small, focused) | Macros | Advanced.
        autoclick_content = QWidget(root_widget, objectName="centralContent")
        content_layout = QVBoxLayout(autoclick_content)
        content_layout.setContentsMargins(16, 10, 16, 12)
        content_layout.setSpacing(10)

        self.error_label = QLabel("", self, objectName="errorLabel")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        content_layout.addWidget(self.error_label)
        content_layout.addWidget(self._build_interval_group())
        content_layout.addWidget(self._build_button_group())
        content_layout.addWidget(self._build_autoclick_options())
        content_layout.addWidget(self._build_stats())
        content_layout.addStretch(1)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setObjectName("scrollArea")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setWidget(autoclick_content)
        self.autoclick_page = self.scroll_area

        macros_scroll = QScrollArea(self)
        macros_scroll.setObjectName("macrosScrollArea")
        macros_scroll.setWidgetResizable(True)
        macros_scroll.setFrameShape(QFrame.Shape.NoFrame)
        macros_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        macros_scroll.setWidget(self._build_macro_panel())
        self.macros_page = macros_scroll

        self.advanced_page = QWidget(self, objectName="advancedPage")
        advanced_layout = QVBoxLayout(self.advanced_page)
        advanced_layout.setContentsMargins(16, 10, 16, 12)
        advanced_layout.addWidget(self._build_advanced())
        advanced_layout.addStretch(1)

        self.tabs = QTabWidget(self, objectName="mainTabs")
        self.tabs.addTab(self.scroll_area, "Autoclicker")
        self.tabs.addTab(macros_scroll, "Macros")
        self.tabs.addTab(self.advanced_page, "Advanced")
        self.tabs.setCurrentWidget(macros_scroll)
        root.addWidget(self.tabs, 1)

        # Sticky action bar (always visible, even when scrolled deep).
        actions_box = QWidget(root_widget)
        actions = QHBoxLayout(actions_box)
        actions.setContentsMargins(16, 8, 16, 4)
        self.start_stop_button = QPushButton("Start clicking", self, objectName="startStopButton")
        self.start_stop_button.setDefault(False)
        self.start_stop_button.clicked.connect(self._on_start_stop)
        self.panic_button = QPushButton("Stop now", self, objectName="panicButton")
        self.panic_button.setToolTip("Emergency stop. Releases any pressed button.")
        self.panic_button.clicked.connect(self._on_panic)
        actions.addWidget(self.start_stop_button, 2)
        actions.addWidget(self.panic_button, 1)
        root.addWidget(actions_box)

        footer_box = QWidget(root_widget)
        footer = QHBoxLayout(footer_box)
        footer.setContentsMargins(16, 0, 16, 10)
        self.settings_button = QPushButton("Settings", self, objectName="settingsButton")
        self.settings_button.clicked.connect(self.settings_requested.emit)
        self.about_button = QPushButton("About", self, objectName="aboutButton")
        self.about_button.clicked.connect(self.show_about)
        self.update_button = QPushButton("Check for updates", self, objectName="updateButton")
        self.update_button.setToolTip("Check GitHub for a newer SteadyClick version")
        self.update_button.clicked.connect(self._on_check_updates)
        self.quit_button = QPushButton("Quit", self, objectName="quitButton")
        self.quit_button.clicked.connect(self.quit_requested.emit)
        footer.addWidget(self.settings_button)
        footer.addWidget(self.about_button)
        footer.addWidget(self.update_button)
        footer.addStretch(1)
        footer.addWidget(self.quit_button)
        root.addWidget(footer_box)

        self.update_status_label = QLabel("", self, objectName="updateStatusLabel")
        self.update_status_label.setWordWrap(True)
        self.update_status_label.setContentsMargins(16, 0, 16, 6)
        self.update_status_label.hide()
        root.addWidget(self.update_status_label)

        self.footer_hint = QLabel("", self, objectName="sectionHint")
        self.footer_hint.setWordWrap(True)
        self.footer_hint.setContentsMargins(16, 0, 16, 10)
        root.addWidget(self.footer_hint)

        self.setCentralWidget(root_widget)
        self._apply_spin_accessible_names()

    def _apply_spin_accessible_names(self) -> None:
        labels = {
            "intervalSpin": "Click interval in milliseconds",
            "patternEndSpin": "Pattern ending interval in milliseconds",
            "durationSpin": "Stop after duration (ms, s, or min)",
            "clicksSpin": "Stop after clicks",
            "jitterSpin": "Timing variation in milliseconds",
            "macroLoopsSpin": "Macro repeat count",
        }
        for obj_name, label in labels.items():
            widget = self.findChild(QSpinBox, obj_name)
            if widget is not None:
                widget.setAccessibleName(label)

    def _build_interval_group(self) -> QWidget:
        group = QGroupBox("Click interval", self)
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        row = QHBoxLayout()
        self.interval_minus = QPushButton("-", self, objectName="intervalMinusButton")
        self.interval_minus.setFixedWidth(40)
        self.interval_minus.setMinimumHeight(36)
        self.interval_minus.setToolTip(f"Slower by {STEP_MS} ms")
        self.interval_minus.setAccessibleName("Increase interval (slower)")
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
        self.interval_plus.setAccessibleName("Decrease interval (faster)")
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

        self._mode_row_widget = QWidget(self, objectName="clickModeRow")
        mode_row_host = QHBoxLayout(self._mode_row_widget)
        mode_row_host.setContentsMargins(0, 0, 0, 0)
        mode_row_host.addWidget(QLabel("Mode:", self))
        self.click_mode_combo = QComboBox(self, objectName="clickModeCombo")
        self.click_mode_combo.addItem("Toggle", "toggle")
        self.click_mode_combo.addItem("Burst", "burst")
        self.click_mode_combo.addItem("Timed", "timed")
        self.click_mode_combo.addItem("Hold", "hold")
        self.click_mode_combo.setMinimumHeight(32)
        self.click_mode_combo.currentIndexChanged.connect(self._on_click_mode_changed)
        mode_row_host.addWidget(self.click_mode_combo)
        mode_row_host.addWidget(QLabel("Pattern:", self))
        self.pattern_combo = QComboBox(self, objectName="patternCombo")
        self.pattern_combo.addItem("Steady", "steady")
        self.pattern_combo.addItem("Ramp up", "ramp_up")
        self.pattern_combo.addItem("Ramp down", "ramp_down")
        self.pattern_combo.addItem("Pulse", "pulse")
        self.pattern_combo.setMinimumHeight(32)
        self.pattern_combo.currentIndexChanged.connect(self._on_pattern_changed)
        mode_row_host.addWidget(self.pattern_combo)
        self.pattern_end_spin = QSpinBox(self, objectName="patternEndSpin")
        self.pattern_end_spin.setRange(MIN_INTERVAL_MS, MAX_INTERVAL_MS)
        self.pattern_end_spin.setSuffix(" ms")
        self.pattern_end_spin.setMinimumHeight(32)
        self.pattern_end_spin.setMinimumWidth(100)
        self.pattern_end_spin.setEnabled(False)
        self.pattern_end_spin.setToolTip("Ending interval for ramp patterns")
        self.pattern_end_spin.valueChanged.connect(self._on_pattern_changed)
        mode_row_host.addWidget(self.pattern_end_spin)
        mode_row_host.addStretch(1)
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

    def _build_autoclick_options(self) -> CollapsibleSection:
        section = CollapsibleSection("Options", expanded=False, parent=self)
        section.setObjectName("autoclickOptionsSection")
        self.autoclick_options_section = section
        section.add_widget(self._mode_row_widget)
        section.add_widget(self._build_limits_group())
        return section

    def _build_limits_group(self) -> QWidget:
        group = QGroupBox("Limits", self)
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        dur_row = QHBoxLayout()
        self.duration_check = QCheckBox("Stop after", self, objectName="durationCheck")
        self.duration_spin = DurationSpinBox("s", self)
        self.duration_spin.setObjectName("durationSpin")
        self.duration_spin.setAccessibleName("Stop after duration (ms, s, or min)")
        self.duration_spin.setRange(1_000, 3_600_000)
        self.duration_spin.setMinimumHeight(36)
        self.duration_spin.setMinimumWidth(120)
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
            value = QLabel("0" if name == "clicksStat" else "—", self, objectName=name)
            cap = QLabel(caption, self, objectName="statCaption")
            box.addWidget(value)
            box.addWidget(cap)
            row.addLayout(box)
            row.addStretch(1)
            stats.append(value)
        self.clicks_stat, self.elapsed_stat, self.last_stop_stat = stats
        return frame

    def _build_advanced(self) -> CollapsibleSection:
        self.advanced_section = CollapsibleSection("Safety & tools", expanded=False, parent=self)
        section = self.advanced_section

        safety_note = QLabel("", self, objectName="sectionHint")
        safety_note.setWordWrap(True)
        self.safety_note = safety_note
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

        trial_row = QHBoxLayout()
        trial_row.addWidget(QLabel("Trial run:", self))
        self.trial_5_button = QPushButton("Test: 5 clicks", self, objectName="trial5Button")
        self.trial_5_button.setMinimumHeight(32)
        self.trial_5_button.setToolTip("Click 5 times, then restore your previous limits")
        self.trial_5_button.clicked.connect(lambda: self._start_trial("clicks"))
        self.trial_10_button = QPushButton("Test: 10 s", self, objectName="trial10Button")
        self.trial_10_button.setMinimumHeight(32)
        self.trial_10_button.setToolTip("Click for 10 seconds, then restore your previous limits")
        self.trial_10_button.clicked.connect(lambda: self._start_trial("seconds"))
        trial_row.addWidget(self.trial_5_button)
        trial_row.addWidget(self.trial_10_button)
        trial_row.addStretch(1)
        section.add_layout(trial_row)

        pad = QFrame(self, objectName="statCard")
        pad_layout = QVBoxLayout(pad)
        pad_hint = QLabel(
            "Click sandbox — aim the mouse here while a trial runs.", self, objectName="sectionHint"
        )
        pad_hint.setWordWrap(True)
        self.click_pad_count = QLabel("Clicks this run: 0", self, objectName="clickPadCount")
        pad_layout.addWidget(pad_hint)
        pad_layout.addWidget(self.click_pad_count)
        section.add_widget(pad)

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

        # Quick image finder (uses the same screen/template matching as macros).
        img_row = QFrame(self, objectName="statCard")
        img_layout = QVBoxLayout(img_row)
        img_title = QLabel("Image search", self, objectName="sectionLabel")
        img_hint = QLabel(
            "Pick a template image, then test-find it in a screen region. Useful for verifying image-step matching.",
            self,
            objectName="sectionHint",
        )
        img_hint.setWordWrap(True)
        img_btns = QHBoxLayout()
        self.find_image_pick_button = QPushButton(
            "Pick template image...", self, objectName="findImagePickButton"
        )
        self.find_image_pick_button.setAccessibleName("Pick template image")
        self.find_image_pick_button.setToolTip("Choose the image to search for on screen.")
        self.find_image_pick_button.clicked.connect(self._on_find_image_pick)
        self.find_image_test_button = QPushButton(
            "Test find", self, objectName="findImageTestButton"
        )
        self.find_image_test_button.setAccessibleName("Test image search")
        self.find_image_test_button.setToolTip(
            "Search the selected screen region for the template image."
        )
        self.find_image_test_button.clicked.connect(self._on_find_image)
        self.find_image_test_button.setEnabled(False)
        img_btns.addWidget(self.find_image_pick_button)
        img_btns.addWidget(self.find_image_test_button)
        img_btns.addStretch(1)
        self.find_image_status = QLabel("No template selected.", self, objectName="sectionHint")
        self.find_image_status.setWordWrap(True)
        self._find_image_template_path = None
        img_layout.addWidget(img_title)
        img_layout.addWidget(img_hint)
        img_layout.addLayout(img_btns)
        img_layout.addWidget(self.find_image_status)
        section.add_widget(img_row)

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

        title = QLabel("Macro", self, objectName="sectionLabel")
        layout.addWidget(title)

        toolbar = QHBoxLayout()
        self.macro_record_button = QPushButton("Record", self, objectName="macroRecordButton")
        self.macro_record_button.setMinimumHeight(36)
        self.macro_record_button.setToolTip("Record clicks and keys into macro steps.")
        self.macro_record_button.clicked.connect(self._on_macro_record)
        self.macro_edit_button = QPushButton("Edit", self, objectName="macroEditButton")
        self.macro_edit_button.setMinimumHeight(36)
        self.macro_edit_button.setToolTip(
            "Open the Macro Builder to record, edit, and add image/pixel search steps."
        )
        self.macro_edit_button.clicked.connect(self._open_macro_builder)
        self.macro_run_button = QPushButton("Play", self, objectName="macroRunButton")
        self.macro_run_button.setMinimumHeight(36)
        self.macro_run_button.setToolTip("Play the macro steps.")
        self.macro_run_button.clicked.connect(lambda _checked=False: self._on_macro_run())
        self.macro_stop_button = QPushButton("Stop", self, objectName="macroStopButton")
        self.macro_stop_button.setMinimumHeight(36)
        self.macro_stop_button.setToolTip("Stop the macro.")
        self.macro_stop_button.clicked.connect(self._on_macro_stop)
        self.macro_dry_run_button = QPushButton("Dry run", self, objectName="macroDryRunButton")
        self.macro_dry_run_button.setMinimumHeight(36)
        self.macro_dry_run_button.setToolTip(
            "Rehearse the macro without clicking or pressing keys."
        )
        self.macro_dry_run_button.clicked.connect(
            lambda _checked=False: self._on_macro_run(dry_run=True)
        )
        for btn in (
            self.macro_record_button,
            self.macro_edit_button,
            self.macro_run_button,
            self.macro_stop_button,
        ):
            toolbar.addWidget(btn)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)

        quick_add = QHBoxLayout()
        quick_add.addWidget(QLabel("Add step:", self))
        self.macro_add_pixel_search_button = QPushButton(
            "Pixel search", self, objectName="macroAddPixelSearchButton"
        )
        self.macro_add_pixel_search_button.setMinimumHeight(32)
        self.macro_add_pixel_search_button.setToolTip(
            "Add a pixel search step (find a color on screen and click it)."
        )
        self.macro_add_pixel_search_button.clicked.connect(self._macro_add_pixel_search)
        self.macro_add_image_search_button = QPushButton(
            "Image search", self, objectName="macroAddImageSearchButton"
        )
        self.macro_add_image_search_button.setMinimumHeight(32)
        self.macro_add_image_search_button.setToolTip(
            "Add an image search step (find an image on screen and click it)."
        )
        self.macro_add_image_search_button.clicked.connect(self._macro_add_image_search)
        quick_add.addWidget(self.macro_add_pixel_search_button)
        quick_add.addWidget(self.macro_add_image_search_button)
        quick_add.addStretch(1)
        quick_add.addWidget(self.macro_dry_run_button)
        layout.addLayout(quick_add)

        self.macro_step_list = QListWidget(self, objectName="macroStepList")
        self.macro_step_list.setAccessibleName("Macro steps")
        self.macro_step_list.setMinimumHeight(220)
        self.macro_step_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.macro_step_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.macro_step_list.model().rowsMoved.connect(lambda *_a: self._macro_sync_from_list())
        layout.addWidget(self.macro_step_list, 1)
        self.macro_steps_empty_hint = QLabel(
            "No steps yet. Press Record, or Edit to add steps manually.",
            self,
            objectName="macroStepsEmptyHint",
        )
        self.macro_steps_empty_hint.setWordWrap(True)
        layout.addWidget(self.macro_steps_empty_hint)

        self.macro_status_label = QLabel("", self, objectName="macroStatus")
        self.macro_status_label.setWordWrap(True)
        self.macro_status_label.setAccessibleName("Macro status")
        self.macro_status_label.setAccessibleDescription(
            "Current macro run state, progress, and the last stop reason."
        )
        self.macro_status_label.setProperty("macroState", "idle")
        layout.addWidget(self.macro_status_label)

        self.macro_manage_section = CollapsibleSection("Manage macros", expanded=False, parent=self)
        self.macro_manage_section.setObjectName("macroManageSection")
        manage = self.macro_manage_section.content_layout

        row2 = QHBoxLayout()
        self.macro_remove_step = QPushButton("Remove selected", self, objectName="macroRemoveStep")
        self.macro_remove_step.setMinimumHeight(32)
        self.macro_remove_step.setAccessibleName("Remove selected step")
        self.macro_remove_step.setToolTip("Remove the selected step from the macro")
        self.macro_remove_step.clicked.connect(self._macro_remove_step)
        self.macro_clear = QPushButton("Clear", self, objectName="macroClear")
        self.macro_clear.setMinimumHeight(32)
        self.macro_clear.setAccessibleName("Clear macro steps")
        self.macro_clear.setToolTip("Remove all steps from the current macro")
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
        manage.addLayout(row2)

        profile_row = QHBoxLayout()
        self.macro_name_edit = QLineEdit(self, objectName="macroNameEdit")
        self.macro_name_edit.setPlaceholderText("Profile name")
        self.macro_name_edit.setMinimumHeight(32)
        self.macro_save_button = QPushButton("Save profile", self, objectName="macroSaveButton")
        self.macro_save_button.setMinimumHeight(32)
        self.macro_save_button.clicked.connect(self._macro_save_profile)
        self.macro_profile_combo = QComboBox(self, objectName="macroProfileCombo")
        self.macro_profile_combo.setAccessibleName("Saved macro profile")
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
        manage.addLayout(profile_row)

        library_title = QLabel("Saved macros", self, objectName="sectionLabel")
        manage.addWidget(library_title)
        filter_row = QHBoxLayout()
        self.macro_folder_combo = QComboBox(self, objectName="macroFolderCombo")
        self.macro_folder_combo.setMinimumHeight(32)
        self.macro_folder_combo.setAccessibleName("Filter macros by folder or view")
        self.macro_folder_combo.currentIndexChanged.connect(
            lambda *_a: self._refresh_macro_library()
        )
        filter_row.addWidget(self.macro_folder_combo, 1)
        self.macro_search_edit = QLineEdit(self, objectName="macroSearchEdit")
        self.macro_search_edit.setPlaceholderText("Search macros…")
        self.macro_search_edit.setMinimumHeight(32)
        self.macro_search_edit.setAccessibleName("Search saved macros")
        self.macro_search_edit.textChanged.connect(lambda *_a: self._refresh_macro_library())
        filter_row.addWidget(self.macro_search_edit, 1)
        manage.addLayout(filter_row)
        self.macro_library_scroll = QScrollArea(self)
        self.macro_library_scroll.setObjectName("macroLibraryScroll")
        self.macro_library_scroll.setWidgetResizable(True)
        self.macro_library_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.macro_library_scroll.setMinimumHeight(120)
        self.macro_library_container = QWidget(self.macro_library_scroll)
        self.macro_library_grid = QGridLayout(self.macro_library_container)
        self.macro_library_grid.setSpacing(8)
        self.macro_library_grid.setContentsMargins(4, 4, 4, 4)
        self.macro_library_scroll.setWidget(self.macro_library_container)
        manage.addWidget(self.macro_library_scroll)

        layout.addWidget(self.macro_manage_section)
        self._macro_refresh_profiles()
        self._refresh_macro_library()
        if self.macro_store.load_errors:
            self._show_macro_message(" ".join(self.macro_store.load_errors), "error")
        return panel

    def _set_macro_steps(self, steps) -> None:
        self._macro_steps = list(steps)
        self._macro_refresh_list()

    def _toggle_recording(self) -> None:
        dialog = self._builder_dialog
        if dialog is None:
            return
        if self._recorder.is_recording:
            self._finish_recording(discard=False)
            return
        try:
            started = self._recorder.start()
        except Exception as exc:
            dialog.status_label.setText(f"Recording could not start: {exc}")
            return
        if started:
            self._pill.attach(self._recorder)
            self._pill.show_pill()
            dialog.set_recording_state(True)
            dialog.status_label.setText(
                "Recording... clicks and shortcuts are captured; typed text is ignored. Use Stop & review (the stop click is not recorded)."
            )

    def _finish_recording(self, discard: bool) -> None:
        if discard:
            self.discard_recording()
            dialog = self._builder_dialog
            if dialog is not None:
                dialog.status_label.setText("Recording discarded - nothing was kept.")
            return
        try:
            result = self._recorder.stop(drop_trailing_click=True)
        except TypeError:
            result = self._recorder.stop()
        self._pill.hide_pill()
        dialog = self._builder_dialog
        if dialog is not None:
            dialog.set_recording_state(False)
            if result.steps:
                dialog._insert_steps(list(result.steps))
                dialog.show_post_record_review(len(result.steps))
            else:
                dialog.show_post_record_review(0)
            excluded = getattr(result, "skipped_excluded", 0)
            excluded_note = f", {excluded} excluded-app events ignored" if excluded else ""
            total_ms = sum(
                step.ms if isinstance(step, DelayStep) else step.hold_ms
                for step in result.steps
                if isinstance(step, (DelayStep, ChordStep))
            )
            total_text = format_duration_ms(total_ms) if result.steps else "0 ms"
            dialog.status_label.setText(
                f"Recorded {len(result.steps)} steps "
                f"(total estimated duration {total_text}, "
                f"{result.skipped_char_events} typed chars ignored, "
                f"{result.dropped_events} moves/wheel dropped{excluded_note}). "
                "Typed text is not captured. Review before running."
            )

    def discard_recording(self) -> None:
        if self._recorder.is_recording:
            self._recorder.discard()
        self._pill.hide_pill()
        if self._builder_dialog is not None:
            self._builder_dialog.set_recording_state(False)

    def _exclude_current_app(self) -> None:
        dialog = self._builder_dialog
        name = foreground_process_name()
        if not name:
            if dialog is not None:
                dialog.status_label.setText("Could not detect the current app.")
            return
        cfg = self.config_from_widgets()
        if name not in cfg.excluded_apps:
            cfg = replace(cfg, excluded_apps=tuple([*cfg.excluded_apps, name]))
            self._base_config = cfg.sanitized()
            self._recorder.excluded_apps = set(self._base_config.excluded_apps)
            self.config_changed.emit(cfg)
        if dialog is not None:
            dialog.status_label.setText(
                f"Excluded {name} - recording pauses while it is in front (saved)."
            )

    def _on_macro_record(self) -> None:
        """Open the Builder and start recording (Macro Recorder-style entry point)."""
        self._open_macro_builder()
        dialog = self._builder_dialog
        if dialog is not None and hasattr(dialog, "record_button"):
            dialog.record_button.click()

    def _macro_add_pixel_search(self) -> None:
        self._open_macro_builder()
        if self._builder_dialog is not None:
            self._builder_dialog.raise_()
            self._builder_dialog.activateWindow()
            self._builder_dialog.add_find_button.click()
            self._builder_dialog.status_label.setText(
                "Next: pick object colors, then pick the scan box."
            )
            if hasattr(self._builder_dialog, "find_pick_object_button"):
                self._builder_dialog.find_pick_object_button.setFocus()

    def _macro_add_image_search(self) -> None:
        self._open_macro_builder()
        if self._builder_dialog is not None:
            self._builder_dialog.raise_()
            self._builder_dialog.activateWindow()
            self._builder_dialog.add_image_button.click()
            self._builder_dialog.status_label.setText(
                "Next: pick an image template and the scan area."
            )
            if hasattr(self._builder_dialog, "find_pick_image_button"):
                self._builder_dialog.find_pick_image_button.setFocus()

    def _open_macro_builder(self) -> None:
        if self._builder_dialog is not None:
            self._builder_dialog.raise_()
            self._builder_dialog.activateWindow()
            return
        dialog = MacroBuilderDialog(
            parent=self,
            steps=list(self._macro_steps),
            runner=self.macro_runner,
            store=self.macro_store,
            pick_region=self._pick_region,
            clipboard=self._steps_clipboard,
        )
        self._builder_dialog = dialog
        dialog.record_toggle_requested.connect(self._toggle_recording)
        dialog.exclude_current_requested.connect(self._exclude_current_app)
        dialog.finished.connect(lambda result: self._on_builder_finished(dialog, result))
        dialog.show()

    def _on_builder_finished(self, dialog, result) -> None:
        if self._recorder.is_recording:
            self.discard_recording()
        if result == int(dialog.DialogCode.Accepted):
            self._set_macro_steps(dialog.result_steps())
        self._builder_dialog = None
        dialog.deleteLater()

    def macro_steps(self) -> tuple:
        return tuple(self._macro_steps)

    def _macro_refresh_list(self, select_row: int | None = None) -> None:
        from steadyclick.core.macro import step_display_label

        self.macro_step_list.clear()
        for step in self._macro_steps:
            item = QListWidgetItem(step_display_label(step))
            item.setData(Qt.ItemDataRole.UserRole, step)
            item.setToolTip(step.describe())
            self.macro_step_list.addItem(item)
        if select_row is not None and 0 <= select_row < len(self._macro_steps):
            self.macro_step_list.setCurrentRow(select_row)
        if hasattr(self, "macro_steps_empty_hint"):
            self.macro_steps_empty_hint.setVisible(not self._macro_steps)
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
        # Panel-side selection only drives Remove/Clear enablement;
        # step editing lives in the Macro Builder popup.
        if not hasattr(self, "macro_remove_step"):
            return
        has_selection = self._selected_step_index() >= 0
        self.macro_remove_step.setEnabled(has_selection)

    def _macro_refresh_profiles(self, select_name: str | None = None) -> None:
        self.macro_profile_combo.clear()
        self.macro_profile_combo.addItems(self.macro_store.list_names())
        if select_name:
            index = self.macro_profile_combo.findText(select_name)
            if index >= 0:
                self.macro_profile_combo.setCurrentIndex(index)

    def _visible_profile_names(self) -> list[str]:
        names = self.macro_store.list_names()
        mode = "all"
        if hasattr(self, "macro_folder_combo"):
            mode = str(self.macro_folder_combo.currentData() or "all")
        if mode == "favorites":
            names = [n for n in names if self.macro_store.metadata(n).favorite]
        elif mode == "recent":
            names = sorted(
                names,
                key=lambda n: (self.macro_store.metadata(n).last_used or "", n),
                reverse=True,
            )
        elif mode != "all":
            names = [n for n in names if self.macro_store.metadata(n).folder == mode]
        query = ""
        if hasattr(self, "macro_search_edit"):
            query = self.macro_search_edit.text().strip().lower()
        if query:
            names = [n for n in names if query in n.lower()]
        return names

    def _refresh_folder_combo(self) -> None:
        if not hasattr(self, "macro_folder_combo"):
            return
        current = self.macro_folder_combo.currentData()
        self.macro_folder_combo.blockSignals(True)
        try:
            self.macro_folder_combo.clear()
            self.macro_folder_combo.addItem("All macros", "all")
            self.macro_folder_combo.addItem("Favorites", "favorites")
            self.macro_folder_combo.addItem("Recent", "recent")
            for folder in self.macro_store.list_folders():
                self.macro_folder_combo.addItem(folder, folder)
            index = self.macro_folder_combo.findData(current) if current else -1
            self.macro_folder_combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            self.macro_folder_combo.blockSignals(False)

    def _refresh_macro_library(self) -> None:
        """Paint saved profiles as a grid of cards (name, size, Load/Delete)."""
        if not hasattr(self, "macro_library_grid"):
            return
        self._refresh_folder_combo()
        grid = self.macro_library_grid
        while grid.count():
            item = grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        names = self._visible_profile_names()
        if not self.macro_store.list_names():
            empty = QLabel(
                "No macros yet - use Record or Edit to create a macro.",
                self.macro_library_container,
            )
            empty.setObjectName("macroEmptyHint")
            grid.addWidget(empty, 0, 0)
            return
        if not names:
            empty = QLabel("(no macros match this filter)", self.macro_library_container)
            empty.setObjectName("sectionHint")
            grid.addWidget(empty, 0, 0)
            return
        for index, name in enumerate(names):
            macro = self.macro_store.get(name)
            meta = self.macro_store.metadata(name)
            card = QFrame(self.macro_library_container, objectName="statCard")
            card.setProperty("profileName", name)
            card.setMinimumWidth(150)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            card_layout.setSpacing(4)
            title_row = QHBoxLayout()
            title = QLabel(name, card, objectName="sectionLabel")
            title.setWordWrap(True)
            star = QPushButton("Favorite", card)
            star.setMinimumHeight(28)
            star.setCheckable(True)
            star.setChecked(meta.favorite)
            star.setAccessibleName(f"Favorite {name}")
            star.setAccessibleDescription(
                "Checked: shown in Favorites" if meta.favorite else "Not in Favorites"
            )
            star.setToolTip(
                f"Remove {name} from Favorites" if meta.favorite else f"Show {name} in Favorites"
            )
            star.clicked.connect(lambda _checked=False, n=name: self._macro_toggle_favorite(n))
            title_row.addWidget(title, 1)
            title_row.addWidget(star)
            detail_text = f"{len(macro.steps)} steps · loops ×{macro.loops}"
            if meta.folder:
                detail_text += f" · {meta.folder}"
            detail = QLabel(detail_text, card, objectName="sectionHint")
            card_layout.addLayout(title_row)
            card_layout.addWidget(detail)
            btn_row = QHBoxLayout()
            load_btn = QPushButton("Load", card)
            load_btn.setMinimumHeight(28)
            load_btn.setAccessibleName(f"Load {name}")
            load_btn.setToolTip(f"Load {name} into the step editor")
            load_btn.clicked.connect(lambda _checked=False, n=name: self._macro_load_named(n))
            folder_btn = QPushButton("Folder…", card)
            folder_btn.setMinimumHeight(28)
            folder_btn.setAccessibleName(f"Set folder for {name}")
            folder_btn.setToolTip(f"Choose a folder for {name}")
            folder_btn.clicked.connect(
                lambda _checked=False, n=name: self._macro_set_card_folder(n)
            )
            delete_btn = QPushButton("Delete", card)
            delete_btn.setMinimumHeight(28)
            delete_btn.setAccessibleName(f"Delete {name}")
            delete_btn.setToolTip(f"Delete saved profile {name}")
            delete_btn.clicked.connect(lambda _checked=False, n=name: self._macro_delete_named(n))
            btn_row.addWidget(load_btn)
            btn_row.addWidget(folder_btn)
            btn_row.addWidget(delete_btn)
            card_layout.addLayout(btn_row)
            grid.addWidget(card, index // 3, index % 3)
        for col in range(3):
            grid.setColumnStretch(col, 1)

    def _macro_toggle_favorite(self, name: str) -> None:
        current = self.macro_store.metadata(name).favorite
        self.macro_store.set_favorite(name, not current)
        self._refresh_macro_library()

    def _macro_set_card_folder(self, name: str) -> None:
        current = self.macro_store.metadata(name).folder
        text, ok = QInputDialog.getText(
            self, "Set folder", f"Folder for '{name}' (blank = none):", text=current
        )
        if not ok:
            return
        self.macro_store.set_folder(name, text)
        self._refresh_macro_library()

    def _macro_load_named(self, name: str) -> None:
        self._macro_refresh_profiles(select_name=name)
        self._macro_load_profile(name)

    def _macro_delete_named(self, name: str) -> None:
        self._macro_delete_profile(name)

    def _macro_save_profile(self) -> None:
        name = self.macro_name_edit.text().strip()
        if not name:
            self._show_macro_message("Give the macro a name to save it as a profile.", "error")
            return
        if not self._macro_steps:
            self._show_macro_message("Add at least one step before saving.", "error")
            return
        macro = Macro(name, steps=tuple(self._macro_steps), loops=self.macro_loops_spin.value())
        self.macro_store.save(macro)
        self._macro_refresh_profiles(select_name=name)
        self._refresh_macro_library()
        self._show_macro_message(f"Saved profile '{name}'.")

    def _macro_load_profile(self, profile_name: str | None = None) -> None:
        name = profile_name or self.macro_profile_combo.currentText()
        macro = self.macro_store.get(name) if name else None
        if macro is not None:
            self.macro_store.touch(name)
        if macro is None:
            self._show_macro_message("No profile selected to load.", "error")
            return
        self._macro_steps = list(macro.steps)
        self.macro_loops_spin.setValue(macro.loops)
        self.macro_name_edit.setText(macro.name)
        self._macro_refresh_list()
        self._show_macro_message(f"Loaded profile '{macro.name}'. Press Run macro to play it.")

    def _macro_delete_profile(self, profile_name: str | None = None) -> None:
        name = profile_name or self.macro_profile_combo.currentText()
        if not name or self.macro_store.get(name) is None:
            self._show_macro_message("No profile selected to delete.", "error")
            return
        answer = QMessageBox.question(
            self,
            "Delete profile?",
            f"Delete saved profile '{name}'? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.macro_store.delete(name):
            self._macro_refresh_profiles()
            self._refresh_macro_library()
            self._show_macro_message(f"Deleted profile '{name}'.")

    def _pick_region(self) -> tuple[int, int, int, int] | None:
        dialog = RegionPickerDialog(parent=self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            return dialog.result_region()
        return None

    def _macro_remove_step(self) -> None:
        row = self.macro_step_list.currentRow()
        if 0 <= row < len(self._macro_steps):
            del self._macro_steps[row]
            select = min(row, len(self._macro_steps) - 1) if self._macro_steps else None
            self._macro_refresh_list(select_row=select)

    def _macro_clear_steps(self) -> None:
        if not self._macro_steps:
            self._macro_refresh_list()
            return
        answer = QMessageBox.question(
            self,
            "Clear macro steps?",
            "Remove all steps from the current macro? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._macro_steps.clear()
        self._macro_refresh_list()

    def _on_macro_run(self, dry_run: bool = False) -> None:
        run_name = self.macro_name_edit.text().strip()
        if run_name and self.macro_store.get(run_name) is not None:
            self.macro_store.touch(run_name)
            self._refresh_macro_library()
        if not self._macro_steps:
            self._show_macro_message("Add at least one step first.", "error")
            return
        macro = Macro(
            "Untitled macro",
            steps=tuple(self._macro_steps),
            loops=self.macro_loops_spin.value(),
        )
        if not self.macro_runner.start(macro, dry_run=dry_run):
            self._show_macro_message("Macro already running.")
            return
        self._update_macro_status()

    def _theme_tokens(self) -> dict[str, str]:
        theme = str(getattr(self._base_config, "theme", "system"))
        return theme_tokens(resolve_dark(theme), contrast=theme == "contrast")

    def _highlight_running_row(self, index: int) -> None:
        """Background-highlight the executing row without stealing selection."""
        if getattr(self, "_highlighted_row", -1) == index:
            return
        self._highlighted_row = index
        brush = QBrush(QColor(self._theme_tokens()["row_running_bg"]))
        for row in range(self.macro_step_list.count()):
            item = self.macro_step_list.item(row)
            if row == index:
                item.setBackground(brush)
            else:
                item.setBackground(QBrush())

    def request_macro_run(self) -> None:
        """GUI-thread entry point used by the global Run-macro hotkey."""
        if self.macro_runner.snapshot().is_running:
            return
        self._on_macro_run()

    def request_macro_stop(self) -> None:
        """GUI-thread entry point; stopping an idle macro is a no-op."""
        if not self.macro_runner.snapshot().is_running:
            return
        self._on_macro_stop()

    def request_panic_cleanup(self) -> None:
        self.discard_recording()
        self._update_macro_status()

    def _on_macro_stop(self) -> None:
        self.macro_runner.stop()
        self._update_macro_status()

    def _set_macro_status(self, text: str | None, state: str) -> None:
        label = self.macro_status_label
        if label.property("macroState") != state:
            label.setProperty("macroState", state)
            style = label.style()
            style.unpolish(label)
            style.polish(label)
            label.update()
        if text is not None and label.text() != text:
            label.setText(text)

    def _show_macro_message(self, text: str, state: str = "idle") -> None:
        if hasattr(self, "macro_status_label"):
            self._set_macro_status(text, state)

    def _update_macro_status(self) -> None:
        if not hasattr(self, "macro_status_label"):
            return
        snap = self.macro_runner.snapshot()
        running = snap.is_running
        key = (
            snap.state,
            snap.dry_run,
            snap.step_index,
            snap.loops_done,
            snap.steps_done,
            snap.last_error,
            snap.last_stop_reason,
            len(self._macro_steps),
        )
        if getattr(self, "_macro_status_key", None) == key:
            return
        self._macro_status_key = key
        self.macro_run_button.setEnabled(not running)
        self.macro_dry_run_button.setEnabled(not running)
        self.macro_stop_button.setEnabled(running)
        if running:
            self._highlight_running_row(snap.step_index)
            total = max(1, len(self._macro_steps))
            index = min(snap.step_index + 1, total)
            mode = "Dry run" if snap.dry_run else "Running"
            self._set_macro_status(
                f"{mode}: step {index} of {total}, "
                f"loop {snap.loops_done + 1}, {snap.steps_done} steps done.",
                "dry_run" if snap.dry_run else "running",
            )
            return
        if getattr(self, "_highlighted_row", -1) >= 0:
            self._highlight_running_row(-1)
        if snap.state.value == "error":
            self._set_macro_status(f"Macro stopped: {snap.last_error}", "error")
        elif snap.steps_done:
            self._set_macro_status(
                f"Macro finished: {snap.steps_done} steps "
                f"({STOP_REASON_LABELS.get(snap.last_stop_reason, '')}).",
                "idle",
            )
        else:
            self._set_macro_status(None, "idle")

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
            self.duration_spin.setValue(config.max_duration_ms or 60_000)
            self.duration_spin.setEnabled(config.max_duration_ms is not None)
            self.clicks_check.setChecked(config.max_clicks is not None)
            self.clicks_spin.setValue(config.max_clicks or 1000)
            self.clicks_spin.setEnabled(config.max_clicks is not None)
            self.focus_check.setChecked(config.stop_when_unfocused)
            self.jitter_spin.setValue(config.jitter_ms)
            self._set_combo_data(self.click_mode_combo, config.mode)
            self._set_combo_data(self.pattern_combo, config.pattern)
            self.pattern_end_spin.setValue(config.pattern_end_ms or config.interval_ms)
            self.pattern_end_spin.setEnabled(config.pattern in ("ramp_up", "ramp_down"))
        finally:
            self._syncing = False
        if hasattr(self, "macro_step_list"):
            snap = self.macro_runner.snapshot()
            target = snap.step_index if snap.is_running else -1
            if getattr(self, "_highlighted_row", -1) >= 0 or target >= 0:
                self._highlighted_row = -2  # force repaint with the new theme tokens
                self._highlight_running_row(target)
        self._update_hotkey_summary(config.hotkeys)
        if hasattr(self, "click_pulse"):
            self.click_pulse.configure(config.click_feedback, config.reduce_motion)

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
                self.duration_spin.value() if self.duration_check.isChecked() else None
            ),
            max_clicks=(self.clicks_spin.value() if self.clicks_check.isChecked() else None),
            stop_when_unfocused=self.focus_check.isChecked(),
            jitter_ms=self.jitter_spin.value(),
            mode=str(self.click_mode_combo.currentData()),
            pattern=str(self.pattern_combo.currentData()),
            pattern_end_ms=(
                self.pattern_end_spin.value()
                if str(self.pattern_combo.currentData()) in ("ramp_up", "ramp_down")
                else None
            ),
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
            mode=cfg.mode,
            pattern=cfg.pattern,
            pattern_end_ms=cfg.pattern_end_ms,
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
            f"Hotkeys:  {bindings.toggle} start/stop  ·  "
            f"{bindings.macro_run} run macro  ·  {bindings.macro_stop} stop macro  ·  "
            f"{bindings.panic} stop now  ·  {bindings.slower} slower  ·  "
            f"{bindings.faster} faster  ·  {bindings.reset} reset speed  ·  "
            f"{bindings.quit} quit"
        )
        self.footer_hint.setText(
            f"{bindings.toggle} start/stop  ·  {bindings.macro_run} run macro  ·  "
            f"{bindings.macro_stop} stop macro  ·  {bindings.panic} emergency stop  ·  "
            f"{bindings.quit} quit"
        )
        self.panic_button.setToolTip(
            f"Emergency stop ({bindings.panic}). Halts clicking and macros, releases inputs."
        )
        self.macro_run_button.setToolTip(f"Run the current macro now ({bindings.macro_run})")
        self.macro_stop_button.setToolTip(f"Stop the running macro ({bindings.macro_stop})")
        self.safety_note.setText(
            "Only click in apps where automation is allowed. Test in a scratch "
            f"window first, and keep the emergency stop ({bindings.panic}) in reach."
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

    @staticmethod
    def _set_combo_data(combo, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _on_click_mode_changed(self, _index: int = -1) -> None:
        if self._syncing:
            return
        mode = str(self.click_mode_combo.currentData())
        if mode == "burst":
            self.clicks_check.setChecked(True)
        elif mode == "timed":
            self.duration_check.setChecked(True)
        self._push_live_config()
        self.config_changed.emit(self.config_from_widgets())

    def _on_pattern_changed(self, *_args) -> None:
        if self._syncing:
            return
        pattern = str(self.pattern_combo.currentData())
        self.pattern_end_spin.setEnabled(pattern in ("ramp_up", "ramp_down"))
        self._push_live_config()
        self.config_changed.emit(self.config_from_widgets())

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
    def _start_trial(self, kind: str) -> None:
        if self._clicker.snapshot().is_running or self._trial_restore is not None:
            return
        self._trial_restore = (
            self.clicks_check.isChecked(),
            self.clicks_spin.value(),
            self.duration_check.isChecked(),
            self.duration_spin.value(),
        )
        self._trial_was_running = False
        if kind == "clicks":
            self.clicks_check.setChecked(True)
            self.clicks_spin.setValue(5)
            self.duration_check.setChecked(False)
        else:
            self.duration_check.setChecked(True)
            self.duration_spin.setValue(10_000)
            self.clicks_check.setChecked(False)
        if not self._clicker.start(self._clicker_config()):
            self._restore_trial_fields()
        else:
            # Mark immediately: a short trial can finish between GUI polls.
            self._trial_was_running = True

    def _restore_trial_fields(self) -> None:
        if self._trial_restore is None:
            return
        clicks_on, clicks_val, duration_on, duration_val = self._trial_restore
        self._trial_restore = None
        self._trial_was_running = False
        self.clicks_spin.setValue(clicks_val)
        self.clicks_check.setChecked(clicks_on)
        self.duration_spin.setValue(duration_val)
        self.duration_check.setChecked(duration_on)

    def _on_trial_snapshot(self, snap: ClickerSnapshot) -> None:
        if snap.is_running:
            if self._trial_restore is not None:
                self._trial_was_running = True
            if snap.clicks_this_run > self._last_seen_clicks:
                try:
                    x, y = self._clicker._mouse.position()  # noqa: SLF001 - own adapter
                except Exception:
                    x, y = 0, 0
                self.click_pulse.show_pulse(x, y)
        elif self._trial_restore is not None and self._trial_was_running:
            self._restore_trial_fields()
        self._last_seen_clicks = snap.clicks_this_run
        if hasattr(self, "click_pad_count"):
            self.click_pad_count.setText(f"Clicks this run: {snap.clicks_this_run}")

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
        self._on_trial_snapshot(snap)
        state_text = {
            ClickerState.STOPPED: "Stopped",
            ClickerState.RUNNING: "Running",
            ClickerState.STOPPING: "Stopping...",
            ClickerState.ERROR: "Stopped (error)",
        }[snap.state]
        self.status_pill.setText(state_text)
        self.status_pill.setProperty("clickerState", snap.state.value)
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

        self.start_stop_button.setText("Stop clicking" if snap.is_running else "Start clicking")
        self.clicks_stat.setText(f"{snap.clicks_this_run:,}")
        seconds = snap.elapsed_ms / 1000.0
        self.elapsed_stat.setText(f"{seconds:.1f} s" if snap.elapsed_ms else "0.0 s")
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

    def _set_update_status(self, text: str, *, error: bool = False) -> None:
        label = getattr(self, "update_status_label", None)
        if label is None:
            return
        label.setText(text)
        label.setProperty("statusKind", "error" if error else "info")
        label.setVisible(bool(text))

    def _on_check_updates(self) -> None:
        """Check GitHub for a newer version and offer to install/open it."""
        import sys

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QApplication

        from steadyclick.update_check import apply_update, check_for_updates, is_installed_version

        self._set_update_status("")
        self.update_button.setEnabled(False)
        self.update_button.setText("Checking...")
        QApplication.processEvents()
        try:
            result = check_for_updates()
        except Exception as exc:
            self._set_update_status(f"Could not check for updates right now. {exc}", error=True)
            return
        finally:
            self.update_button.setEnabled(True)
            self.update_button.setText("Check for updates")

        if not result:
            self._set_update_status(f"SteadyClick {__version__} is the latest version.")
            return

        latest_version, release_url, assets = result
        can_auto_update = bool(getattr(sys, "frozen", False))
        if can_auto_update:
            prompt = (
                f"A newer version is available: {latest_version}\n\n"
                f"Current version: {__version__}\n\n"
                "Download and install the update now? SteadyClick will restart after updating."
            )
            yes_label = "Update now"
        else:
            prompt = (
                f"A newer version is available: {latest_version}\n\n"
                f"Current version: {__version__}\n\n"
                "Auto-update is available in the packaged app.\n"
                "Open the release page to download it?"
            )
            yes_label = "Open release page"

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle("Update available")
        box.setText(prompt)
        install_btn = box.addButton(yes_label, QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(install_btn)
        box.exec()
        if box.clickedButton() is not install_btn:
            return

        if not can_auto_update:
            QDesktopServices.openUrl(QUrl(release_url))
            return

        self.update_button.setEnabled(False)
        self.update_button.setText("Updating...")
        QApplication.processEvents()
        ok = False
        err: Exception | None = None
        try:
            ok = apply_update(latest_version, release_url, assets)
        except Exception as exc:
            err = exc
        if not ok:
            self.update_button.setEnabled(True)
            self.update_button.setText("Check for updates")
            detail = f" {err}" if err else ""
            self._set_update_status(
                "Could not download/install the update automatically."
                f"{detail} You can download it from the release page instead.",
                error=True,
            )
            QDesktopServices.openUrl(QUrl(release_url))
            return

        if is_installed_version():
            QMessageBox.information(
                self,
                "Update installer started",
                f"SteadyClick {latest_version} installer was downloaded and started.\n\n"
                "Finish the installer, then reopen SteadyClick.",
            )
            QApplication.quit()
            return

        QMessageBox.information(
            self,
            "Update installed",
            f"SteadyClick {latest_version} was downloaded. The app will restart now.",
        )
        # Restart the updated executable.
        try:
            import os
            import subprocess

            subprocess.Popen([sys.executable], cwd=os.path.dirname(sys.executable))
        except Exception as exc:
            self.update_button.setEnabled(True)
            self.update_button.setText("Check for updates")
            self._set_update_status(
                f"Update installed, but restart failed: {exc} Please close and reopen SteadyClick.",
                error=True,
            )
            return
        QApplication.quit()

    def _on_find_image_pick(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select template image",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp);;All files (*.*)",
        )
        if not path:
            return
        self._find_image_template_path = path
        name = path.replace("\\", "/").split("/")[-1]
        self.find_image_status.setText(f"Template: {name}")
        self.find_image_test_button.setEnabled(True)

    def _on_find_image(self) -> None:
        path = getattr(self, "_find_image_template_path", None)
        if not path:
            self.find_image_status.setText("Pick a template image first.")
            return
        region = self._pick_region()
        if region is None:
            return
        try:
            from steadyclick.core.imaging import best_template_match
            from steadyclick.core.screen import load_image_frame

            template = load_image_frame(path)
            frame = self.macro_runner.capture_region(region)
            match = best_template_match(frame, template, scales=(0.75, 1.0, 1.5), grayscale=True)
        except Exception as exc:
            self.find_image_status.setText(f"Find failed: {exc}")
            return
        if match is None:
            self.find_image_status.setText("No match found in the selected region.")
            return
        scale = frame.pixel_scale or 1.0
        gx = frame.origin_x + int(round(match.x / scale))
        gy = frame.origin_y + int(round(match.y / scale))
        gw = max(1, int(round(match.width / scale)))
        gh = max(1, int(round(match.height / scale)))
        self.find_image_status.setText(
            f"Match: score={match.score:.2f} at ({gx}, {gy}) size {gw}x{gh} (scale {match.scale:.2f})"
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self.close_to_tray_enabled and not self._quitting:
            event.ignore()
            self.hide()
            self.tray_hide_requested.emit()
            return
        super().closeEvent(event)
