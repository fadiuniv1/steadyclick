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
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from steadyclick import __version__
from steadyclick.core.clicker import Clicker, ClickerConfig
from steadyclick.core.config import AppConfig
from steadyclick.core.safety import (
    HARD_MAX_CLICKS,
    MAX_INTERVAL_MS,
    MIN_INTERVAL_MS,
    STEP_MS,
    clicks_per_second,
)
from steadyclick.core.state import (
    STOP_REASON_LABELS,
    ClickerSnapshot,
    ClickerState,
    MouseButton,
)
from steadyclick.platform.windows import foreground_window, is_foreground


class MainWindow(QMainWindow):
    config_changed = Signal(object)  # AppConfig
    settings_requested = Signal()
    quit_requested = Signal()
    tray_hide_requested = Signal()

    def __init__(self, config: AppConfig, clicker: Clicker, parent=None) -> None:
        super().__init__(parent)
        self._clicker = clicker
        self._base_config = config.sanitized()
        self.close_to_tray_enabled = self._base_config.close_to_tray
        self._quitting = False
        self._syncing = False

        self.setWindowTitle("SteadyClick")
        self.setMinimumSize(560, 800)
        self.resize(620, 850)
        self._build_ui()
        self.set_config(self._base_config)
        self.update_snapshot(clicker.snapshot())

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(250)
        self._elapsed_timer.timeout.connect(
            lambda: self.update_snapshot(self._clicker.snapshot(), sync_interval=False)
        )
        self._elapsed_timer.start()

    # -- construction -------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget(objectName="central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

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

        safety_note = QLabel(
            "Only click in apps where automation is allowed. Test in a scratch "
            "window first, and keep the emergency stop (F12) in reach.",
            objectName="sectionHint",
        )
        safety_note.setWordWrap(True)
        root.addWidget(safety_note)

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
        root.addWidget(self._build_safety_group())
        root.addWidget(self._build_stats())

        hotkeys_row = QHBoxLayout()
        self.hotkey_summary = QLabel("", self, objectName="sectionHint")
        self.hotkey_summary.setWordWrap(True)
        hotkeys_row.addWidget(self.hotkey_summary, 1)
        root.addLayout(hotkeys_row)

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

    def _build_safety_group(self) -> QWidget:
        group = QGroupBox("Safety limits", self)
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

        self.focus_check = QCheckBox(
            "Stop when the target window loses focus", self, objectName="focusCheck"
        )
        self.focus_check.setToolTip(
            "Start with the hotkey after focusing the app you want to click in. "
            "Clicking stops as soon as that window is no longer in front."
        )
        self.focus_check.toggled.connect(self._on_limits_edited)
        layout.addWidget(self.focus_check)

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
        layout.addLayout(jitter_row)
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
