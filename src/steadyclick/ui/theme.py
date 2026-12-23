"""Visual tokens for SteadyClick: a careful desktop instrument.

Quiet by default; the only loud elements are the current state and the
emergency stop. No decorative motion, no colour-only status meaning.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path


def bundled_font_files() -> list[Path]:
    """Locate bundled Atkinson Hyperlegible TTFs (dev, installed, frozen)."""
    candidates: list[Path] = []
    package_dir = Path(__file__).resolve().parent.parent
    candidates.append(package_dir / "assets" / "fonts")
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "steadyclick" / "assets" / "fonts")
        candidates.append(Path(meipass) / "assets" / "fonts")
    candidates.append(Path(__file__).resolve().parents[2] / "assets" / "fonts")
    for directory in candidates:
        if directory.is_dir():
            files = sorted(directory.glob("*.ttf"))
            if files:
                return files
    return []


_fonts_registered_count: int | None = None


def register_bundled_fonts() -> int:
    """Register bundled fonts with Qt; returns how many loaded (0 = fallback).

    Safe to call without a running QGuiApplication (returns 0) and safe to
    call repeatedly (result is cached after the first successful load).
    """
    global _fonts_registered_count
    if _fonts_registered_count is not None:
        return _fonts_registered_count
    from PySide6.QtGui import QFontDatabase, QGuiApplication

    if QGuiApplication.instance() is None:
        return 0
    files = bundled_font_files()
    if not files:
        _fonts_registered_count = 0
        return 0
    loaded = 0
    for font_file in files:
        if QFontDatabase.addApplicationFont(str(font_file)) >= 0:
            loaded += 1
    _fonts_registered_count = loaded
    return loaded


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


def resolve_dark(theme: str, *, system_dark: bool | None = None) -> bool:
    """Resolve a theme setting to the dark palette flag.

    ``contrast`` deliberately uses the light palette with high-contrast token
    overrides. ``system`` asks Qt for the OS colour scheme when available.
    """
    if theme == "dark":
        return True
    if theme in ("light", "contrast"):
        return False
    if system_dark is not None:
        return bool(system_dark)
    try:
        from PySide6.QtGui import QGuiApplication

        scheme = QGuiApplication.styleHints().colorScheme()  # Qt >= 6.5
        return str(scheme.name).lower().endswith("dark")
    except Exception:
        return False


def theme_tokens(dark: bool, contrast: bool = False) -> dict[str, str]:
    """Return the palette tokens used by the stylesheet and custom painting."""
    c = dict(DARK if dark else LIGHT)
    if contrast:
        c.update(
            {
                "ink": "#FFFFFF" if dark else "#000000",
                "canvas": "#000000" if dark else "#FFFFFF",
                "paper": "#111111" if dark else "#FFFFFF",
                "muted": "#CBD5E1" if dark else "#1F2937",
                "line": "#94A3B8",
                "field": "#1E293B" if dark else "#F1F5F9",
                "signal": "#5EEAD4" if dark else "#065F46",
                "signal_dark": "#5EEAD4" if dark else "#064E3B",
                "danger": "#FCA5A5" if dark else "#991B1B",
                "danger_dark": "#FCA5A5" if dark else "#7F1D1D",
            }
        )
    # Derived semantic tokens keep state styling on the palette, never hex.
    c.setdefault("disabled_bg", c["field"])
    c.setdefault("disabled_ink", c["muted"])
    c.setdefault("pressed_bg", c["running_bg"])
    c.setdefault("row_running_bg", c["running_bg"])
    c.setdefault("dry_run_bg", c["field"])
    return c


def build_stylesheet(
    dark: bool,
    scale: float = 1.0,
    density: str = "comfortable",
    contrast: bool = False,
    font_family: str = "atkinson",
) -> str:
    c = theme_tokens(dark, contrast)
    css = f"""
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
QScrollArea {{
    background: {c["canvas"]};
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: {c["canvas"]};
}}
QWidget#centralContent {{
    background: transparent;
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
}}
QLabel#statCaption, QLabel#cpsLabel, QLabel#sectionHint {{
    color: {c["muted"]};
}}
QLabel#macroStatus {{
    color: {c["muted"]};
    padding: 4px 8px;
    border-radius: 6px;
    border: 1px solid transparent;
}}
QLabel#macroStatus[macroState="running"] {{
    background: {c["running_bg"]};
    color: {c["signal_dark"]};
    border: 1px solid {c["signal"]};
}}
QLabel#macroStatus[macroState="dry_run"] {{
    background: {c["dry_run_bg"]};
    color: {c["signal_dark"]};
    border: 1px solid {c["signal"]};
}}
QLabel#macroStatus[macroState="error"] {{
    background: {c["error_bg"]};
    color: {c["danger"]};
    border: 1px solid {c["danger"]};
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
QPushButton:pressed {{
    background: {c["pressed_bg"]};
    border-color: {c["signal_dark"]};
}}
QPushButton:checked {{
    background: {c["running_bg"]};
    border-color: {c["signal"]};
    color: {c["signal_dark"]};
}}
QPushButton:disabled, QPushButton#startStopButton:disabled,
QPushButton#panicButton:disabled {{
    background: {c["disabled_bg"]};
    color: {c["disabled_ink"]};
    border-color: {c["line"]};
}}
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
QPushButton#intervalMinusButton, QPushButton#intervalPlusButton {{
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 18px;
    font-weight: 700;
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
    if font_family != "atkinson":
        css = css.replace('"Atkinson Hyperlegible", ', "")
    if scale != 1.0:
        css = re.sub(
            r"font-size: (\d+)px",
            lambda m: f"font-size: {max(1, round(int(m.group(1)) * scale))}px",
            css,
        )
    if density == "compact":
        css = css.replace("padding: 7px 14px", "padding: 4px 10px")
        css = css.replace("padding: 5px 8px", "padding: 3px 6px")
    return css
