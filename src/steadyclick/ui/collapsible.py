"""A collapsible section: header button + hideable content."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget


class CollapsibleSection(QWidget):
    def __init__(self, title: str, expanded: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("collapsibleSection")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.header_button = QPushButton(objectName="collapsibleHeader", parent=self)
        self.header_button.setCheckable(True)
        self.header_button.setChecked(expanded)
        self.header_button.setStyleSheet("text-align: left; font-weight: 700;")
        self.header_button.toggled.connect(self.set_expanded)
        layout.addWidget(self.header_button)

        self.content = QFrame(objectName="collapsibleContent", parent=self)
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(4, 2, 4, 2)
        self.content_layout.setSpacing(8)
        layout.addWidget(self.content)

        self._title = title
        self.set_expanded(expanded)

    def _update_header(self) -> None:
        arrow = "▾" if self.is_expanded() else "▸"
        self.header_button.setText(f"{arrow}  {self._title}")

    def title(self) -> str:
        return self._title

    def is_expanded(self) -> bool:
        return self.content.isVisible() if self.isVisible() else self._expanded

    _expanded = False

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = bool(expanded)
        self.content.setVisible(self._expanded)
        if self.header_button.isChecked() != self._expanded:
            self.header_button.setChecked(self._expanded)
        self._update_header()

    def add_widget(self, widget: QWidget) -> QWidget:
        self.content_layout.addWidget(widget)
        return widget

    def add_layout(self, layout) -> None:
        self.content_layout.addLayout(layout)

    def add_label(self, text: str) -> QLabel:
        label = QLabel(text, self.content)
        label.setWordWrap(True)
        self.content_layout.addWidget(label)
        return label
