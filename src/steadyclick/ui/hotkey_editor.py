"""A line-edit widget that records a hotkey from the keyboard."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QLineEdit

from steadyclick.core.hotkeys import normalize_hotkey

_SPECIAL_KEYS = {
    Qt.Key.Key_F1: "F1",
    Qt.Key.Key_F2: "F2",
    Qt.Key.Key_F3: "F3",
    Qt.Key.Key_F4: "F4",
    Qt.Key.Key_F5: "F5",
    Qt.Key.Key_F6: "F6",
    Qt.Key.Key_F7: "F7",
    Qt.Key.Key_F8: "F8",
    Qt.Key.Key_F9: "F9",
    Qt.Key.Key_F10: "F10",
    Qt.Key.Key_F11: "F11",
    Qt.Key.Key_F12: "F12",
    Qt.Key.Key_Escape: "Esc",
    Qt.Key.Key_Space: "Space",
    Qt.Key.Key_Enter: "Enter",
    Qt.Key.Key_Return: "Enter",
    Qt.Key.Key_Tab: "Tab",
    Qt.Key.Key_Backspace: "Backspace",
    Qt.Key.Key_Delete: "Delete",
    Qt.Key.Key_Insert: "Insert",
    Qt.Key.Key_Home: "Home",
    Qt.Key.Key_End: "End",
    Qt.Key.Key_PageUp: "PageUp",
    Qt.Key.Key_PageDown: "PageDown",
    Qt.Key.Key_Up: "Up",
    Qt.Key.Key_Down: "Down",
    Qt.Key.Key_Left: "Left",
    Qt.Key.Key_Right: "Right",
}

_MODIFIER_KEYS = {
    Qt.Key.Key_Control,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Alt,
    Qt.Key.Key_Meta,
}


def spec_from_key_event(event: QKeyEvent) -> str | None:
    """Build a canonical hotkey spec from a Qt key event, or None to ignore."""
    key = event.key()
    if key in _MODIFIER_KEYS or key == Qt.Key.Key_unknown:
        return None
    mods = event.modifiers()
    parts: list[str] = []
    if mods & Qt.KeyboardModifier.ControlModifier:
        parts.append("Ctrl")
    if mods & Qt.KeyboardModifier.ShiftModifier:
        parts.append("Shift")
    if mods & Qt.KeyboardModifier.AltModifier:
        parts.append("Alt")
    if mods & Qt.KeyboardModifier.MetaModifier:
        parts.append("Meta")
    if key in _SPECIAL_KEYS:
        parts.append(_SPECIAL_KEYS[key])
    else:
        text = event.text()
        if len(text) == 1 and text.isprintable() and text != " ":
            parts.append(text.upper())
        elif text == " ":
            parts.append("Space")
        else:
            return None
    try:
        return normalize_hotkey("+".join(parts))
    except ValueError:
        return None


class HotkeyLineEdit(QLineEdit):
    """Click *Capture*, then press the new combination."""

    captured = Signal(str)
    recording_changed = Signal(bool)

    def __init__(self, value: str = "", parent=None) -> None:
        super().__init__(value, parent)
        self.setObjectName("hotkeyEdit")
        self.setReadOnly(True)
        self.setPlaceholderText("Not set")
        self._recording = False

    @property
    def recording(self) -> bool:
        return self._recording

    def set_value(self, spec: str) -> None:
        self.setText(spec)

    def value(self) -> str:
        return self.text().strip()

    def start_recording(self) -> None:
        self._recording = True
        self.setPlaceholderText("Press a key combination…")
        self.setFocus()
        self.recording_changed.emit(True)

    def stop_recording(self) -> None:
        if self._recording:
            self._recording = False
            self.setPlaceholderText("Not set")
            self.recording_changed.emit(False)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if not self._recording:
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Escape and not (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.stop_recording()
            return
        spec = spec_from_key_event(event)
        if spec is None:
            return  # bare modifier: keep waiting
        self.setText(spec)
        self.stop_recording()
        self.captured.emit(spec)
