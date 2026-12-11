"""System-tray icon and menu."""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


def make_app_icon(running: bool = False) -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#B42318" if running else "#0F766E"))
    painter.setPen(QColor("#B42318" if running else "#0B5C56"))
    painter.drawEllipse(4, 4, 56, 56)
    # Simple pointer arrow, drawn in white.
    painter.setBrush(QColor("#FFFFFF"))
    painter.setPen(QColor("#FFFFFF"))
    painter.drawPolygon(
        [
            QPoint(24, 16),
            QPoint(24, 48),
            QPoint(38, 36),
            QPoint(46, 46),
            QPoint(52, 42),
            QPoint(44, 32),
            QPoint(56, 32),
        ]
    )
    painter.end()
    return QIcon(pixmap)


class TrayIcon(QObject):
    toggle_requested = Signal()
    panic_requested = Signal()
    settings_requested = Signal()
    quit_requested = Signal()
    show_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._available = QSystemTrayIcon.isSystemTrayAvailable()
        self.icon = QSystemTrayIcon(make_app_icon(False), self)
        self.icon.setToolTip("SteadyClick — stopped")

        menu = QMenu()
        self._toggle_action = QAction("Start clicking", self)
        self._toggle_action.triggered.connect(self.toggle_requested.emit)
        panic = QAction("Stop now", self)
        panic.triggered.connect(self.panic_requested.emit)
        show = QAction("Show window", self)
        show.triggered.connect(self.show_requested.emit)
        settings = QAction("Settings…", self)
        settings.triggered.connect(self.settings_requested.emit)
        quit_action = QAction("Quit SteadyClick", self)
        quit_action.triggered.connect(self.quit_requested.emit)
        for action in (self._toggle_action, panic, show, settings, quit_action):
            menu.addAction(action)
        self.icon.setContextMenu(menu)
        self.icon.activated.connect(self._on_activated)

    @property
    def available(self) -> bool:
        return self._available

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_requested.emit()

    def set_running(self, running: bool) -> None:
        self._toggle_action.setText("Stop clicking" if running else "Start clicking")
        self.icon.setIcon(make_app_icon(running))
        self.icon.setToolTip(
            "SteadyClick — running (use Stop now / emergency hotkey)"
            if running
            else "SteadyClick — stopped"
        )

    def show(self) -> None:
        if self._available:
            self.icon.show()

    def hide(self) -> None:
        self.icon.hide()
