"""Application assembly: Qt app, clicker, hotkeys, tray, config, shutdown."""

from __future__ import annotations

import contextlib
import logging
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from steadyclick.core.clicker import Clicker, ClickerConfig
from steadyclick.core.config import AppConfig, load_config, save_config
from steadyclick.core.hotkeys import HoldHotkey, HotkeyManager
from steadyclick.core.keyboard import create_keyboard
from steadyclick.core.macro import MacroRunner
from steadyclick.core.mouse import create_mouse
from steadyclick.core.profiles import MacroStore
from steadyclick.core.safety import STEP_MS
from steadyclick.core.screen import QtScreenCapture
from steadyclick.core.state import ClickerSnapshot
from steadyclick.platform.windows import foreground_window, is_foreground
from steadyclick.ui.main_window import MainWindow, clamped_window_geometry
from steadyclick.ui.settings_dialog import SettingsDialog
from steadyclick.ui.theme import build_stylesheet, register_bundled_fonts, resolve_dark
from steadyclick.ui.tray import TrayIcon, make_app_icon

log = logging.getLogger("steadyclick")


class SnapshotBridge(QObject):
    """Marshals clicker/hotkey callbacks onto the GUI thread."""

    snapshot = Signal(object)
    quit_requested = Signal()
    toggle_requested = Signal()
    macro_run_requested = Signal()
    macro_stop_requested = Signal()
    panic_ui_requested = Signal()
    hold_press_requested = Signal()
    hold_release_requested = Signal()


def _is_dark(theme: str) -> bool:
    return resolve_dark(theme)


def apply_theme(
    app: QApplication,
    theme: str,
    *,
    text_scale_percent: int = 100,
    density: str = "comfortable",
    font_family: str = "atkinson",
) -> None:
    contrast = theme == "contrast"
    app.setStyleSheet(
        build_stylesheet(
            _is_dark(theme),
            scale=text_scale_percent / 100.0,
            density=density,
            contrast=contrast,
            font_family=font_family,
        )
    )


class SteadyClickApp(QObject):
    def __init__(
        self,
        app: QApplication,
        config: AppConfig | None = None,
        config_path: Path | None = None,
        mouse=None,
        keyboard=None,
        macro_store=None,
        screen=None,
        hold_factory=None,
        hotkey_factory=None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._app = app
        self.config_path = config_path
        self.config: AppConfig = (config or AppConfig()).sanitized()
        self.bridge = SnapshotBridge(self)
        self.bridge.snapshot.connect(self._on_snapshot)
        self.bridge.quit_requested.connect(self.shutdown)

        mouse_adapter = mouse or create_mouse()
        self.clicker = Clicker(mouse_adapter, on_snapshot=self.bridge.snapshot.emit)
        if macro_store is None and config_path is not None:
            macro_store = MacroStore(config_path.parent / "macros.json")
        templates_dir = macro_store.path.parent / "templates" if macro_store is not None else None
        self.macro_runner = MacroRunner(
            mouse_adapter,
            keyboard or create_keyboard(),
            screen=screen or QtScreenCapture(),
            templates_dir=templates_dir,
        )
        self.window = MainWindow(
            self.config, self.clicker, macro_runner=self.macro_runner, macro_store=macro_store
        )
        # Sync the core with saved settings so hotkey-only speed changes
        # start from the values the window shows.
        self.clicker.set_interval(self.config.interval_ms)
        self.clicker.set_button(self.config.button)
        self.window.setWindowIcon(make_app_icon(False))
        self.window.config_changed.connect(self._on_config_changed)
        self.window.settings_requested.connect(self.open_settings)
        self.window.quit_requested.connect(self.shutdown)
        self.window.tray_hide_requested.connect(self._on_hidden_to_tray)
        self.bridge.toggle_requested.connect(self._toggle_from_hotkey)
        self.bridge.macro_run_requested.connect(self.window.request_macro_run)
        self.bridge.macro_stop_requested.connect(self.window.request_macro_stop)
        self.bridge.panic_ui_requested.connect(self.window.request_panic_cleanup)
        self.bridge.hold_press_requested.connect(self._hold_press)
        self.bridge.hold_release_requested.connect(self._hold_release)

        self.tray = TrayIcon(self)
        self.tray.toggle_requested.connect(self._toggle_from_hotkey)
        self.tray.panic_requested.connect(self._panic_stop_all)
        self.tray.settings_requested.connect(self.open_settings)
        self.tray.quit_requested.connect(self.shutdown)
        self.tray.show_requested.connect(self._show_window)
        self.tray.show()
        self.window.tray_hide_requested.connect(
            lambda: (
                self.tray.icon.showMessage(
                    "SteadyClick is still running in the tray.",
                    "Use Stop now in the tray menu, or the emergency-stop hotkey.",
                    make_app_icon(True),
                    3000,
                )
                if self.tray.available
                else None
            )
        )

        self.hotkeys = HotkeyManager(
            self.config.hotkeys,
            self._hotkey_callbacks(),
            listener_factory=hotkey_factory,
        )
        errors = self.hotkeys.register()
        self.hold_hotkey = HoldHotkey(
            self.config.hotkeys.toggle,
            self.bridge.hold_press_requested.emit,
            self.bridge.hold_release_requested.emit,
            listener_factory=hold_factory,
        )
        errors = errors + self.hold_hotkey.register()
        self.hotkey_errors = errors
        if errors:
            self.window.show_error(
                "Some global hotkeys could not be registered. Another app may "
                "already use them — open Settings to choose different keys. " + " ".join(errors)
            )

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self._save_config_now)

        self._lock_file: QLockFile | None = None
        self._shutting_down = False

    # -- single instance ------------------------------------------------------------
    def acquire_single_instance(self) -> bool:
        lock_path = Path(tempfile.gettempdir()) / "steadyclick.lock"
        self._lock_file = QLockFile(str(lock_path))
        self._lock_file.setStaleLockTime(0)
        return self._lock_file.tryLock(100)

    # -- hotkey callbacks (may run on the listener thread; all are thread-safe) -------
    def _hotkey_callbacks(self) -> dict:
        return {
            "toggle": self.bridge.toggle_requested.emit,
            "panic": self._panic_stop_all,
            "slower": lambda: self.clicker.adjust_interval(STEP_MS),
            "faster": lambda: self.clicker.adjust_interval(-STEP_MS),
            "reset": self.clicker.reset_interval,
            "quit": self.bridge.quit_requested.emit,
            "macro_run": self.bridge.macro_run_requested.emit,
            "macro_stop": self.bridge.macro_stop_requested.emit,
        }

    def _panic_stop_all(self) -> None:
        """Emergency stop: halt clicking *and* any running macro immediately."""
        self.clicker.panic_stop()
        self.macro_runner.panic_stop()
        if getattr(self, "window", None) is not None:
            self.bridge.panic_ui_requested.emit()

    def _hold_press(self) -> None:
        # Only meaningful in hold mode; in toggle modes the regular
        # GlobalHotKeys toggle callback owns the same key press.
        if self.window.config_from_widgets().mode != "hold":
            return
        if not self.clicker.snapshot().is_running:
            self._start_from_hotkey_config(self.window.config_from_widgets())

    def _hold_release(self) -> None:
        if self.window.config_from_widgets().mode != "hold":
            return
        if self.clicker.snapshot().is_running:
            self.clicker.stop()

    def _toggle_from_hotkey(self) -> None:
        if self.clicker.snapshot().is_running:
            self.clicker.stop()
            return
        self._start_from_hotkey_config(self.window.config_from_widgets())

    def _start_from_hotkey_config(self, cfg) -> None:
        clicker_cfg = ClickerConfig(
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
        checker = None
        if cfg.stop_when_unfocused:
            hwnd = foreground_window()
            # If the hotkey was pressed while SteadyClick itself is focused,
            # there is no external target to guard yet.
            if hwnd and hwnd != int(self.window.winId()):

                def checker(h=hwnd):
                    return is_foreground(h)

        self.clicker.start(clicker_cfg, target_checker=checker)

    # -- wiring -----------------------------------------------------------------------
    def _on_snapshot(self, snap: ClickerSnapshot) -> None:
        window = getattr(self, "window", None)
        if window is None:
            return  # still constructing; the window snapshots the core itself
        window.update_snapshot(snap)
        tray = getattr(self, "tray", None)
        if tray is not None:
            tray.set_running(snap.is_running)
        window.setWindowIcon(make_app_icon(snap.is_running))

    def _on_config_changed(self, config: AppConfig) -> None:
        self.config = config.sanitized()
        self.window.close_to_tray_enabled = self.config.close_to_tray
        self._save_timer.start()

    def _save_config_now(self) -> None:
        try:
            cfg = self.window.config_from_widgets()
            geo = self.window.geometry()
            cfg = replace(
                cfg,
                hotkeys=self.config.hotkeys,
                theme=self.config.theme,
                close_to_tray=self.config.close_to_tray,
                text_scale_percent=self.config.text_scale_percent,
                density=self.config.density,
                font_family=self.config.font_family,
                click_feedback=self.config.click_feedback,
                reduce_motion=self.config.reduce_motion,
                window_x=geo.x(),
                window_y=geo.y(),
                window_width=geo.width(),
                window_height=geo.height(),
            )
            save_config(cfg, self.config_path)
            self.config = cfg.sanitized()
        except OSError as exc:
            log.warning("Could not save settings: %s", exc)

    def _on_hidden_to_tray(self) -> None:
        pass  # tray message handled at connect time

    def _show_window(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def open_settings(self) -> None:
        dialog = SettingsDialog(
            self.config.hotkeys,
            self.config.theme,
            self.config.close_to_tray,
            parent=self.window,
            text_scale_percent=self.config.text_scale_percent,
            density=self.config.density,
            font_family=self.config.font_family,
            click_feedback=self.config.click_feedback,
            reduce_motion=self.config.reduce_motion,
        )
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        new_bindings = dialog.bindings()
        errors: list[str] = []
        if new_bindings != self.config.hotkeys:
            old_bindings = self.config.hotkeys
            errors = self.hotkeys.rebind(new_bindings)
            applied = not any("restored" in message for message in errors)
            if applied and new_bindings.toggle != old_bindings.toggle:
                hold_errors = self.hold_hotkey.rebind(new_bindings.toggle)
                if hold_errors:
                    errors = hold_errors + self.hotkeys.rebind(old_bindings)
                    applied = False
            if applied:
                self.config = replace(self.config, hotkeys=new_bindings)
                self.window.set_hotkey_bindings(new_bindings)
        self.config = replace(
            self.config,
            theme=dialog.theme(),
            close_to_tray=dialog.close_to_tray(),
            text_scale_percent=dialog.text_scale_percent(),
            density=dialog.density(),
            font_family=dialog.font_family(),
            click_feedback=dialog.click_feedback(),
            reduce_motion=dialog.reduce_motion(),
        )
        if errors:
            self.window.show_error(
                "Those hotkeys could not be registered; your previous hotkeys "
                "were kept. " + " ".join(errors)
            )
        else:
            self.window.clear_error()
        self.window.close_to_tray_enabled = self.config.close_to_tray
        self.window.click_pulse.configure(self.config.click_feedback, self.config.reduce_motion)
        apply_theme(
            self._app,
            self.config.theme,
            text_scale_percent=self.config.text_scale_percent,
            density=self.config.density,
            font_family=self.config.font_family,
        )
        self._save_timer.start()
        # Persist immediately rather than waiting for the debounce timer.
        self._save_timer.stop()
        self._save_config_now()

    # -- lifecycle ----------------------------------------------------------------------
    def start(self) -> None:
        screens = [
            (s.geometry().x(), s.geometry().y(), s.geometry().width(), s.geometry().height())
            for s in QGuiApplication.screens()
        ]
        restored = clamped_window_geometry(
            self.config.window_x,
            self.config.window_y,
            self.config.window_width,
            self.config.window_height,
            screens,
        )
        if restored is not None:
            self.window.setGeometry(*restored)
        self.window.show()
        self.window.raise_()
        if self.hotkey_errors:
            log.warning("Hotkey registration errors: %s", self.hotkey_errors)

    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        with contextlib.suppress(Exception):
            self._save_config_now()
        self.hotkeys.unregister_all()
        self.hold_hotkey.unregister_all()
        self.macro_runner.shutdown()
        self.clicker.shutdown()
        self.tray.hide()
        self.window.prepare_to_quit()
        self.window.close()
        self._app.quit()


def run_app(argv: list[str] | None = None) -> int:
    from steadyclick.core.config import default_config_path

    app = QApplication(argv if argv is not None else sys.argv[:1])
    app.setApplicationName("SteadyClick")
    app.setOrganizationName("SteadyClick")
    app.setQuitOnLastWindowClosed(False)
    register_bundled_fonts()

    # Check single-instance *before* building anything that could click
    # or register hotkeys.
    lock_file = QLockFile(str(Path(tempfile.gettempdir()) / "steadyclick.lock"))
    lock_file.setStaleLockTime(0)
    if not lock_file.tryLock(100):
        QMessageBox.information(
            None,
            "SteadyClick is already running",
            "SteadyClick is already running. Check the system tray — only one "
            "copy should control the mouse at a time.",
        )
        return 0

    config, error = load_config(default_config_path())
    controller = SteadyClickApp(app, config)
    controller._lock_file = lock_file
    apply_theme(
        app,
        config.theme,
        text_scale_percent=config.text_scale_percent,
        density=config.density,
        font_family=config.font_family,
    )
    if error:
        controller.window.show_error(error)
    controller.start()
    return int(app.exec())
