"""Reusable duration spin box that understands ms, s, min, h, and m:ss."""

from __future__ import annotations

from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QSpinBox

from steadyclick.core.durations import (
    duration_input_state,
    format_duration_ms,
    parse_duration_ms,
)

DURATION_TOOLTIP = (
    "Type a duration using ms, s, or min — for example 500 ms, 2 s, "
    "1.5 s, 1 min, 1:30, or 1 min 30 s."
)


class DurationSpinBox(QSpinBox):
    """Stores milliseconds internally; displays and accepts human units.

    A bare number uses ``default_unit`` so existing fields keep their
    historical meaning (ms for macro delays, s for Stop after). Values
    are always clamped to the spin box range, which callers set from the
    core safety caps.
    """

    def __init__(self, default_unit: str = "ms", parent=None) -> None:
        super().__init__(parent)
        self._default_unit = default_unit
        self.setKeyboardTracking(False)
        self.setToolTip(DURATION_TOOLTIP)
        self.setAccessibleDescription(DURATION_TOOLTIP)

    @property
    def default_unit(self) -> str:
        return self._default_unit

    def textFromValue(self, value: int) -> str:  # noqa: N802 - Qt override
        return format_duration_ms(value)

    def valueFromText(self, text: str) -> int:  # noqa: N802 - Qt override
        try:
            return parse_duration_ms(
                text,
                default_unit=self._default_unit,
                min_ms=self.minimum(),
                max_ms=self.maximum(),
            )
        except ValueError:
            return self.value()

    def validate(self, text: str, pos: int):  # noqa: N802 - Qt override
        state = duration_input_state(text, default_unit=self._default_unit)
        mapping = {
            "acceptable": QValidator.State.Acceptable,
            "intermediate": QValidator.State.Intermediate,
            "invalid": QValidator.State.Invalid,
        }
        return mapping[state], text, pos

    def fixup(self, text: str) -> str:  # noqa: N802 - Qt override
        try:
            value = parse_duration_ms(
                text,
                default_unit=self._default_unit,
                min_ms=self.minimum(),
                max_ms=self.maximum(),
            )
        except ValueError:
            return self.textFromValue(self.value())
        return self.textFromValue(value)
