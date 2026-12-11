"""Drag-to-select-a-screen-region overlay used by the find-color tools.

The overlay shows a screenshot of the cursor's screen while you drag.
That screenshot exists only in memory for the picking session and is
discarded when the dialog closes; it is never saved or logged.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import (
    QColor,
    QCursor,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QDialog


def normalize_rect(a: tuple[int, int], b: tuple[int, int]) -> tuple[int, int, int, int]:
    """(x, y, w, h) spanning two points; a degenerate point becomes 1×1."""
    x = min(a[0], b[0])
    y = min(a[1], b[1])
    w = max(1, abs(a[0] - b[0]))
    h = max(1, abs(a[1] - b[1]))
    return (x, y, w, h)


class RegionPickerDialog(QDialog):
    def __init__(self, parent=None, screen=None) -> None:
        super().__init__(parent)
        self._screen = (
            screen or QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        )
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        if self._screen is not None:
            geo = self._screen.geometry()
            self.setGeometry(geo)
            self._background: QPixmap = self._screen.grabWindow(0)
        else:  # headless fallback (tests): a blank 800x600 surface
            self.setGeometry(0, 0, 800, 600)
            self._background = QPixmap(800, 600)
            self._background.fill(QColor("#20302C"))
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._start: tuple[int, int] | None = None
        self._current: tuple[int, int] | None = None

    def has_selection(self) -> bool:
        return self._start is not None and self._current is not None

    def result_region(self) -> tuple[int, int, int, int] | None:
        if not self.has_selection():
            return None
        local_x, local_y, w, h = normalize_rect(self._start, self._current)  # type: ignore[arg-type]
        geo = self.geometry()
        return (geo.x() + local_x, geo.y() + local_y, w, h)

    # -- interaction ---------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = (event.pos().x(), event.pos().y())
            self._current = self._start
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._start is not None:
            self._current = (event.pos().x(), event.pos().y())
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._start is not None:
            self._current = (event.pos().x(), event.pos().y())
            self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.has_selection():
            self.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.drawPixmap(self.rect(), self._background)
        if self.has_selection():
            x, y, w, h = normalize_rect(self._start, self._current)  # type: ignore[arg-type]
            painter.fillRect(x, y, w, h, QColor(15, 118, 110, 70))
            painter.setPen(QPen(QColor("#0F766E"), 2))
            painter.drawRect(x, y, w, h)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(
                QPoint(x + 6, max(16, y - 8)),
                f"{w} × {h} — Enter to confirm, Esc to cancel",
            )
        else:
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(
                QPoint(12, 24),
                "Drag to select a region — Esc to cancel",
            )
        painter.end()
        super().paintEvent(event)
