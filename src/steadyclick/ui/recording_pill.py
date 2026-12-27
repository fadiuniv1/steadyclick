"""Visible recording indicator pill (always on top while recording)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class RecordingPill(QWidget):
    stop_requested = Signal()
    discard_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setObjectName("recordingPill")
        self.setStyleSheet(
            "QWidget#recordingPill { background: #B42318; border-radius: 14px; }"
            "QLabel { color: #FFFFFF; }"
            "QPushButton { color: #FFFFFF; border: 1px solid #FFFFFF; "
            "border-radius: 6px; padding: 3px 8px; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(8)
        self.dot_label = QLabel("REC", self)
        self.dot_label.setStyleSheet("color: #FFFFFF; font-weight: 700;")
        self.label = QLabel("Recording 0:00 - 0 events", self, objectName="recordingLabel")
        self.stop_button = QPushButton("Stop & review", self, objectName="pillStopButton")
        self.stop_button.setAccessibleName("Stop recording and review steps")
        self.stop_button.clicked.connect(self.stop_requested.emit)
        self.discard_button = QPushButton("Discard", self, objectName="pillDiscardButton")
        self.discard_button.setAccessibleName("Discard recording")
        self.discard_button.clicked.connect(self.discard_requested.emit)
        layout.addWidget(self.dot_label)
        layout.addWidget(self.label)
        layout.addWidget(self.stop_button)
        layout.addWidget(self.discard_button)

        self._recorder = None
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh_stats)
        self.hide()

    def attach(self, recorder) -> None:
        self._recorder = recorder

    def show_pill(self) -> None:
        self.refresh_stats()
        self.show()
        self.raise_()
        self._timer.start()

    def hide_pill(self) -> None:
        self._timer.stop()
        self.hide()

    def refresh_stats(self) -> None:
        recorder = self._recorder
        if recorder is None:
            return
        try:
            elapsed = float(recorder.elapsed_s())
            count = int(recorder.event_count)
            excluded = bool(getattr(recorder, "is_excluded", lambda: False)())
        except Exception:
            return
        minutes = int(elapsed // 60)
        seconds = int(elapsed % 60)
        state = " (excluded app)" if excluded else ""
        self.label.setText(f"Recording{state} {minutes}:{seconds:02d} - {count} events")
        self.dot_label.setText("REC" if int(elapsed * 2) % 2 == 0 else "   ")
