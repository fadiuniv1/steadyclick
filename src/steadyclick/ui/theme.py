"""Visual tokens for SteadyClick: a careful desktop instrument.

Quiet by default; the only loud elements are the current state and the
emergency stop. No decorative motion, no colour-only status meaning.
"""

from __future__ import annotations

LIGHT = {
    "ink": "#17211F",
    "canvas": "#EEF1F0",
    "paper": "#FFFFFF",
    "signal": "#0F766E",
    "signal_dark": "#0B5C56",
    "danger": "#B42318",
    "danger_dark": "#8F1D13",
    "muted": "#5F6B68",
    "line": "#D3DBD8",
    "field": "#F7F9F8",
    "running_bg": "#E3F2EF",
    "error_bg": "#FDECEA",
}

DARK = {
    "ink": "#E7EFEC",
    "canvas": "#141B1A",
    "paper": "#1C2422",
    "signal": "#2AB7A7",
    "signal_dark": "#2AB7A7",
    "danger": "#F97066",
    "danger_dark": "#F97066",
    "muted": "#9DB4AF",
    "line": "#33413D",
    "field": "#232D2A",
    "running_bg": "#17332F",
    "error_bg": "#3A1E1B",
}


def build_stylesheet(dark: bool) -> str:
    c = DARK if dark else LIGHT
    return f"""
* {{
    font-family: "Atkinson Hyperlegible", "Segoe UI", "Noto Sans", sans-serif;
    font-size: 14px;
    color: {c["ink"]};
}}
QMainWindow, QDialog {{
    background: {c["canvas"]};
}}
QWidget#central {{
    background: {c["canvas"]};
}}
QLabel#titleLabel {{
    font-size: 22px;
    font-weight: 700;
}}
QLabel#subtitleLabel {{
    color: {c["muted"]};
}}
QLabel#statusPill {{
    font-weight: 700;
    padding: 4px 12px;
    border-radius: 11px;
    background: {c["field"]};
    border: 1px solid {c["line"]};
}}
QLabel#statusPill[clickerState="running"] {{
    background: {c["running_bg"]};
    color: {c["signal_dark"]};
    border: 1px solid {c["signal"]};
}}
QLabel#statusPill[clickerState="error"] {{
    background: {c["error_bg"]};
    color: {c["danger"]};
    border: 1px solid {c["danger"]};
}}
QLabel#statValue {{
    font-size: 17px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
}}
QLabel#statCaption, QLabel#cpsLabel, QLabel#sectionHint {{
    color: {c["muted"]};
}}
QLabel#sectionLabel {{
    font-weight: 700;
    font-size: 15px;
}}
QLabel#errorLabel {{
    color: {c["danger"]};
    background: {c["error_bg"]};
    border: 1px solid {c["danger"]};
    border-radius: 6px;
    padding: 8px 10px;
}}
QPushButton {{
    background: {c["paper"]};
    border: 1px solid {c["line"]};
    border-radius: 7px;
    padding: 7px 14px;
}}
QPushButton:hover {{ border-color: {c["signal"]}; }}
QPushButton:focus, QRadioButton:focus, QCheckBox:focus,
QSpinBox:focus, QSlider:focus, QComboBox:focus, QLineEdit:focus {{
    outline: 2px solid {c["signal"]};
    outline-offset: 1px;
}}
QPushButton#startStopButton {{
    background: {c["signal"]};
    border: 1px solid {c["signal_dark"]};
    color: #FFFFFF;
    font-size: 16px;
    font-weight: 700;
    padding: 11px 18px;
    border-radius: 8px;
}}
QPushButton#startStopButton:hover {{ background: {c["signal_dark"]}; }}
QPushButton#panicButton {{
    background: {c["paper"]};
    border: 2px solid {c["danger"]};
    color: {c["danger"]};
    font-size: 16px;
    font-weight: 700;
    padding: 11px 18px;
    border-radius: 8px;
}}
QPushButton#panicButton:hover {{
    background: {c["danger"]};
    color: #FFFFFF;
}}
QPushButton#presetButton, QPushButton#stepButton {{
    padding: 5px 10px;
}}
QSpinBox, QComboBox, QLineEdit {{
    background: {c["field"]};
    border: 1px solid {c["line"]};
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: {c["signal"]};
}}
QSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 20px;
}}
QSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 20px;
}}
QSpinBox#intervalSpin {{
    font-size: 20px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    padding: 6px 8px;
}}
QSlider::groove:horizontal {{
    height: 6px;
    background: {c["line"]};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 18px;
    margin: -6px 0;
    border-radius: 9px;
    background: {c["signal"]};
    border: 2px solid {c["paper"]};
}}
QSlider::sub-page:horizontal {{ background: {c["signal"]}; border-radius: 3px; }}
QGroupBox {{
    background: {c["paper"]};
    border: 1px solid {c["line"]};
    border-radius: 9px;
    margin-top: 12px;
    padding-top: 10px;
    font-weight: 700;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
}}
QFrame#statCard {{
    background: {c["paper"]};
    border: 1px solid {c["line"]};
    border-radius: 9px;
}}
QListWidget {{
    background: {c["paper"]};
    color: {c["ink"]};
    border: 1px solid {c["line"]};
    border-radius: 6px;
    padding: 4px;
}}
QListWidget::item {{
    color: {c["ink"]};
    padding: 3px 6px;
}}
QListWidget::item:selected {{
    background: {c["running_bg"]};
    color: {c["ink"]};
}}
QToolTip {{
    background: {c["ink"]};
    color: {c["paper"]};
    border: none;
    padding: 5px 8px;
}}
QMenu {{
    background: {c["paper"]};
    border: 1px solid {c["line"]};
    padding: 4px;
}}
QMenu::item {{ padding: 6px 22px; border-radius: 4px; }}
QMenu::item:selected {{ background: {c["running_bg"]}; }}
"""
