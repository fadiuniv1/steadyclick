"""Validated, per-user configuration with atomic saves and safe recovery."""

from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from steadyclick.core.hotkeys import HotkeyBindings
from steadyclick.core.safety import (
    DEFAULT_MAX_CLICKS,
    DEFAULT_MAX_DURATION_MS,
    HARD_MAX_CLICKS,
    HARD_MAX_DURATION_MS,
    clamp_interval,
    clamp_jitter,
    clamp_optional_limit,
)
from steadyclick.core.state import ClickMode, ClickPattern, MouseButton

THEMES = ("system", "light", "dark", "contrast")
DENSITIES = ("comfortable", "compact")
FONT_FAMILIES = ("atkinson", "system")

# Recording exclusions (privacy/safety defaults). Users can add more via the Builder.
# Matching is case-insensitive on the foreground process name.
DEFAULT_EXCLUDED_APPS: tuple[str, ...] = (
    # Browsers
    "chrome.exe",
    "chrome",
    "msedge.exe",
    "msedge",
    "firefox.exe",
    "firefox",
    "brave.exe",
    "brave",
    "opera.exe",
    "opera",
    "vivaldi.exe",
    "vivaldi",
    "chromium.exe",
    "chromium",
    # Password managers
    "1password.exe",
    "1password",
    "bitwarden.exe",
    "bitwarden",
    "keepass.exe",
    "keepass",
    "keepassxc.exe",
    "keepassxc",
    "lastpass.exe",
    "lastpass",
    "dashlane.exe",
    "dashlane",
    "nordpass.exe",
    "nordpass",
)


def _clamp_dim(value: object, lo: int, hi: int, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return max(lo, min(hi, int(value)))


def _clamp_pos(value: object) -> int:
    return _clamp_dim(value, -10_000, 10_000, 0)


def _clamp_text_scale(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 100
    return max(85, min(150, int(value)))


def default_config_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "SteadyClick" / "config.toml"


@dataclass(frozen=True, slots=True)
class AppConfig:
    interval_ms: int = 100
    button: MouseButton = MouseButton.LEFT
    max_clicks: int | None = DEFAULT_MAX_CLICKS
    max_duration_ms: int | None = DEFAULT_MAX_DURATION_MS
    stop_when_unfocused: bool = False
    jitter_ms: int = 0
    theme: str = "system"
    close_to_tray: bool = False
    text_scale_percent: int = 100
    density: str = "comfortable"
    font_family: str = "atkinson"
    mode: str = "toggle"
    pattern: str = "steady"
    pattern_end_ms: int | None = None
    window_x: int = 0
    window_y: int = 0
    window_width: int = 560
    window_height: int = 600
    excluded_apps: tuple = DEFAULT_EXCLUDED_APPS
    click_feedback: bool = True
    reduce_motion: bool = False
    hotkeys: HotkeyBindings = field(default_factory=HotkeyBindings)

    def sanitized(self) -> AppConfig:
        theme = str(self.theme).lower()
        if theme not in THEMES:
            theme = "system"
        density = str(self.density).lower()
        if density not in DENSITIES:
            density = "comfortable"
        font_family = str(self.font_family).lower()
        if font_family not in FONT_FAMILIES:
            font_family = "atkinson"
        try:
            mode = ClickMode(str(self.mode)).value
        except ValueError:
            mode = ClickMode.TOGGLE.value
        try:
            pattern = ClickPattern(str(self.pattern)).value
        except ValueError:
            pattern = ClickPattern.STEADY.value
        cfg = replace(
            self,
            interval_ms=clamp_interval(self.interval_ms),
            button=MouseButton.from_value(self.button),
            max_clicks=clamp_optional_limit(self.max_clicks, hard_max=HARD_MAX_CLICKS),
            max_duration_ms=clamp_optional_limit(
                self.max_duration_ms, hard_max=HARD_MAX_DURATION_MS
            ),
            jitter_ms=clamp_jitter(self.jitter_ms),
            theme=theme,
            text_scale_percent=_clamp_text_scale(self.text_scale_percent),
            density=density,
            font_family=font_family,
            mode=mode,
            pattern=pattern,
            pattern_end_ms=(
                clamp_interval(self.pattern_end_ms) if self.pattern_end_ms is not None else None
            ),
            stop_when_unfocused=bool(self.stop_when_unfocused),
            close_to_tray=bool(self.close_to_tray),
            click_feedback=bool(self.click_feedback),
            reduce_motion=bool(self.reduce_motion),
            window_x=_clamp_pos(self.window_x),
            window_y=_clamp_pos(self.window_y),
            window_width=_clamp_dim(self.window_width, 480, 10_000, 560),
            window_height=_clamp_dim(self.window_height, 420, 10_000, 600),
            excluded_apps=tuple(
                str(a).strip().lower() for a in (self.excluded_apps or ()) if str(a).strip()
            )[:50],
        )
        # Duplicate hotkeys must never reach the hotkey manager.
        try:
            cfg.hotkeys.validate()
        except ValueError:
            cfg = replace(cfg, hotkeys=HotkeyBindings())
        return cfg

    def to_dict(self) -> dict:
        c = self.sanitized()
        return {
            "interval_ms": c.interval_ms,
            "button": c.button.value,
            "max_clicks": c.max_clicks,
            "max_duration_ms": c.max_duration_ms,
            "stop_when_unfocused": c.stop_when_unfocused,
            "jitter_ms": c.jitter_ms,
            "theme": c.theme,
            "close_to_tray": c.close_to_tray,
            "text_scale_percent": c.text_scale_percent,
            "density": c.density,
            "font_family": c.font_family,
            "mode": c.mode,
            "pattern": c.pattern,
            "pattern_end_ms": c.pattern_end_ms if c.pattern_end_ms is not None else 0,
            "click_feedback": c.click_feedback,
            "reduce_motion": c.reduce_motion,
            "window_x": c.window_x,
            "window_y": c.window_y,
            "window_width": c.window_width,
            "window_height": c.window_height,
            "excluded_apps": list(c.excluded_apps),
            "hotkeys": {
                "toggle": c.hotkeys.toggle,
                "panic": c.hotkeys.panic,
                "slower": c.hotkeys.slower,
                "faster": c.hotkeys.faster,
                "reset": c.hotkeys.reset,
                "quit": c.hotkeys.quit,
                "macro_run": c.hotkeys.macro_run,
                "macro_stop": c.hotkeys.macro_stop,
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> AppConfig:
        if not isinstance(data, dict):
            return cls()
        hotkeys_data = data.get("hotkeys") if isinstance(data.get("hotkeys"), dict) else {}
        try:
            hotkeys = HotkeyBindings.from_dict(hotkeys_data or None)
        except ValueError:
            hotkeys = HotkeyBindings()
        base = cls()
        has = data.__contains__
        return cls(
            interval_ms=clamp_interval(data.get("interval_ms", base.interval_ms)),
            button=MouseButton.from_value(data.get("button", base.button)),
            max_clicks=(
                clamp_optional_limit(data["max_clicks"], hard_max=HARD_MAX_CLICKS)
                if has("max_clicks")
                else base.max_clicks
            ),
            max_duration_ms=(
                clamp_optional_limit(data["max_duration_ms"], hard_max=HARD_MAX_DURATION_MS)
                if has("max_duration_ms")
                else base.max_duration_ms
            ),
            stop_when_unfocused=bool(data.get("stop_when_unfocused", base.stop_when_unfocused)),
            jitter_ms=clamp_jitter(data.get("jitter_ms", base.jitter_ms)),
            theme=str(data.get("theme", base.theme)),
            close_to_tray=bool(data.get("close_to_tray", base.close_to_tray)),
            text_scale_percent=_clamp_text_scale(data.get("text_scale_percent", 100)),
            density=str(data.get("density", base.density)),
            font_family=str(data.get("font_family", base.font_family)),
            click_feedback=bool(data.get("click_feedback", base.click_feedback)),
            reduce_motion=bool(data.get("reduce_motion", base.reduce_motion)),
            window_x=_clamp_pos(data.get("window_x", base.window_x)),
            window_y=_clamp_pos(data.get("window_y", base.window_y)),
            window_width=_clamp_dim(data.get("window_width", base.window_width), 480, 10_000, 560),
            window_height=_clamp_dim(
                data.get("window_height", base.window_height), 420, 10_000, 600
            ),
            excluded_apps=(
                tuple(str(a) for a in data.get("excluded_apps", ()) if isinstance(a, str))
                if isinstance(data.get("excluded_apps"), (list, tuple))
                else base.excluded_apps
            ),
            mode=str(data.get("mode", base.mode)),
            pattern=str(data.get("pattern", base.pattern)),
            pattern_end_ms=(
                clamp_interval(data["pattern_end_ms"]) if data.get("pattern_end_ms") else None
            ),
            hotkeys=hotkeys,
        ).sanitized()


def _toml_value(value: object) -> str:
    if isinstance(value, (list, tuple)):
        inner = ", ".join(_toml_value(item) for item in value)
        return f"[{inner}]"
    if value is None:
        return '""'  # sentinel handled on load; None limits are written as 0
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def _render_toml(data: dict) -> str:
    lines: list[str] = []
    hotkeys = data.pop("hotkeys", {})
    for key, value in data.items():
        # A limit of 0/null means "no limit". Written explicitly so the
        # user can see the choice in the file.
        if key in ("max_clicks", "max_duration_ms") and value is None:
            lines.append(f"{key} = 0")
        else:
            lines.append(f"{key} = {_toml_value(value)}")
    lines.append("")
    lines.append("[hotkeys]")
    for key, value in hotkeys.items():
        lines.append(f"{key} = {_toml_value(value)}")
    return "\n".join(lines) + "\n"


def load_config(path: Path | None = None) -> tuple[AppConfig, str | None]:
    """Return (config, error). Corrupt files recover to safe defaults."""
    path = path or default_config_path()
    if not path.exists():
        return AppConfig(), None
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except Exception as exc:  # corrupt TOML, permission errors, etc.
        try:
            backup = path.with_suffix(".toml.bak")
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
        except OSError:
            pass
        return (
            AppConfig(),
            f"Your settings file could not be read ({exc}). Safe defaults were loaded.",
        )
    # 0 means "no limit" in our file format.
    for key in ("max_clicks", "max_duration_ms"):
        if data.get(key) == 0:
            data[key] = None
    return AppConfig.from_dict(data), None


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Atomic save: write temp file in the same directory, then replace."""
    path = path or default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = _render_toml(config.to_dict())
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
