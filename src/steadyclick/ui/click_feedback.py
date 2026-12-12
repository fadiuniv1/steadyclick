"""Click feedback pulse: a brief ring drawn at the click point.

Frameless translucent overlay; a no-op when feedback is disabled or
reduced motion is on. It never interacts with input.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

_SIZE = 72
_STEP = 0.09


class ClickPulse(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedSize(_SIZE, _SIZE)
        self.setAccessibleName("Click feedback pulse")
        self._enabled = True
        self._reduce_motion = False
        self._progress = 1.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def configure(self, enabled: bool, reduce_motion: bool = False) -> None:
        self._enabled = bool(enabled)
        self._reduce_motion = bool(reduce_motion)
        if not self._enabled or self._reduce_motion:
            self._timer.stop()
            self.hide()

    def show_pulse(self, global_x: int, global_y: int) -> None:
        if not self._enabled or self._reduce_motion:
            return
        self._progress = 0.0
        self.move(int(global_x) - _SIZE // 2, int(global_y) - _SIZE // 2)
        self.show()
        self.raise_()
        self._timer.start()
        self.update()

    def _tick(self) -> None:
        self._progress += _STEP
        if self._progress >= 1.0:
            self._timer.stop()
            self.hide()
            return
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        alpha = max(0, int(220 * (1.0 - self._progress)))
        radius = 8 + self._progress * 26
        center = _SIZE / 2
        painter.setPen(QPen(QColor(15, 118, 110, alpha), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(
            int(center - radius), int(center - radius), int(radius * 2), int(radius * 2)
        )
        painter.setPen(QPen(QColor(15, 118, 110, alpha), 2))
        painter.drawEllipse(int(center - 2), int(center - 2), 4, 4)
        painter.end()
