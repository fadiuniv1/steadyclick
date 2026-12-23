import pytest

from steadyclick.core.config import AppConfig, default_config_path, load_config, save_config
from steadyclick.core.hotkeys import HotkeyBindings
from steadyclick.core.safety import (
    DEFAULT_INTERVAL_MS,
    HARD_MAX_CLICKS,
    MAX_INTERVAL_MS,
    MIN_INTERVAL_MS,
)
from steadyclick.core.state import MouseButton


def test_defaults_are_conservative():
    c = AppConfig()
    assert c.interval_ms == DEFAULT_INTERVAL_MS == 100
    assert c.button is MouseButton.LEFT
    assert c.max_clicks == 1000
    assert c.max_duration_ms == 60_000
    assert c.stop_when_unfocused is False
    assert c.hotkeys.toggle == "F6"
    assert c.hotkeys.panic == "F12"
    assert c.hotkeys.quit == "Ctrl+Shift+Q"


def test_interval_is_clamped_not_exploitable():
    assert AppConfig.from_dict({"interval_ms": 1}).interval_ms == MIN_INTERVAL_MS
    assert AppConfig.from_dict({"interval_ms": 10**9}).interval_ms == MAX_INTERVAL_MS
    assert AppConfig.from_dict({"interval_ms": "soon"}).interval_ms == DEFAULT_INTERVAL_MS


def test_invalid_button_falls_back():
    assert AppConfig.from_dict({"button": "banana"}).button is MouseButton.LEFT
    assert AppConfig.from_dict({"button": "right"}).button is MouseButton.RIGHT


def test_hard_caps_on_limits():
    c = AppConfig.from_dict({"max_clicks": 10**12, "max_duration_ms": 10**12})
    assert c.max_clicks <= HARD_MAX_CLICKS


def test_round_trip(tmp_path):
    p = tmp_path / "config.toml"
    original = AppConfig(
        interval_ms=250, button=MouseButton.RIGHT, max_clicks=None, jitter_ms=10, theme="dark"
    )
    save_config(original, p)
    loaded, err = load_config(p)
    assert err is None
    assert loaded.interval_ms == 250
    assert loaded.button is MouseButton.RIGHT
    assert loaded.max_clicks is None
    assert loaded.jitter_ms == 10
    assert loaded.theme == "dark"


def test_corrupt_config_recovers_to_safe_defaults(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text("this is = not valid toml [[[", encoding="utf-8")
    loaded, err = load_config(p)
    assert err
    assert loaded.interval_ms == DEFAULT_INTERVAL_MS
    # backup of the corrupt file is kept
    assert list(tmp_path.glob("*.bak"))


def test_missing_config_returns_defaults_without_error(tmp_path):
    loaded, err = load_config(tmp_path / "nope.toml")
    assert err is None
    assert loaded.interval_ms == DEFAULT_INTERVAL_MS


def test_duplicate_hotkeys_rejected():
    with pytest.raises(ValueError):
        HotkeyBindings(toggle="F6", panic="F6")


def test_atomic_save_preserves_valid_file_on_failure(tmp_path, monkeypatch):
    p = tmp_path / "config.toml"
    save_config(AppConfig(interval_ms=200), p)
    before = p.read_text(encoding="utf-8")

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", boom)
    with pytest.raises(OSError):
        save_config(AppConfig(interval_ms=300), p)
    assert p.read_text(encoding="utf-8") == before


def test_excluded_apps_privacy_defaults_and_overrides():
    c = AppConfig()
    # Privacy/safety defaults exclude common browsers and password managers.
    assert "chrome.exe" in c.excluded_apps
    assert "msedge.exe" in c.excluded_apps
    assert "1password.exe" in c.excluded_apps
    assert "keepassxc.exe" in c.excluded_apps
    # Missing key (older configs) keeps the safe defaults.
    loaded = AppConfig.from_dict({"interval_ms": 100})
    assert "chrome.exe" in loaded.excluded_apps
    # Explicit list overrides defaults (user can clear/edit).
    cleared = AppConfig.from_dict({"excluded_apps": []})
    assert cleared.excluded_apps == ()
    custom = AppConfig.from_dict({"excluded_apps": ["MyApp.exe", "  "]})
    assert custom.excluded_apps == ("myapp.exe",)


def test_macro_hotkeys_default_load_and_round_trip(tmp_path):
    c = AppConfig()
    assert c.hotkeys.macro_run == "F10"
    assert c.hotkeys.macro_stop == "F11"
    # Legacy configs without the new keys pick up safe defaults.
    legacy = AppConfig.from_dict(
        {"hotkeys": {"toggle": "F6", "panic": "F12", "slower": "F7", "faster": "F8"}}
    )
    assert legacy.hotkeys.macro_run == "F10"
    assert legacy.hotkeys.macro_stop == "F11"
    # Duplicate new hotkeys in a file fall back to the default full set.
    dup = AppConfig.from_dict({"hotkeys": {"macro_run": "F6"}})
    assert dup.hotkeys == HotkeyBindings()
    custom = AppConfig(hotkeys=HotkeyBindings(macro_run="Ctrl+F10", macro_stop="Ctrl+F11"))
    p = tmp_path / "config.toml"
    save_config(custom, p)
    text = p.read_text(encoding="utf-8")
    assert 'macro_run = "Ctrl+F10"' in text
    assert 'macro_stop = "Ctrl+F11"' in text
    loaded, err = load_config(p)
    assert err is None
    assert loaded.hotkeys.macro_run == "Ctrl+F10"
    assert loaded.hotkeys.macro_stop == "Ctrl+F11"


def test_window_geometry_defaults_and_clamps():
    c = AppConfig()
    assert (c.window_x, c.window_y, c.window_width, c.window_height) == (0, 0, 560, 600)
    clamped = AppConfig.from_dict(
        {"window_x": -5000, "window_y": 99999, "window_width": 100, "window_height": 99999}
    )
    assert clamped.window_width == 480
    assert clamped.window_height == 10_000
    assert clamped.window_x == -5000
    assert clamped.window_y == 10_000
    bad = AppConfig.from_dict({"window_width": "wide", "window_height": None})
    assert bad.window_width == 560
    assert bad.window_height == 600


def test_click_feedback_defaults():
    c = AppConfig()
    assert c.click_feedback is True
    assert c.reduce_motion is False
    assert AppConfig.from_dict({"click_feedback": False}).click_feedback is False
    assert AppConfig.from_dict({"reduce_motion": True}).reduce_motion is True


def test_text_scale_and_appearance_defaults_and_clamps():
    c = AppConfig()
    assert c.text_scale_percent == 100
    assert c.density == "comfortable"
    assert c.font_family == "atkinson"
    assert AppConfig.from_dict({"text_scale_percent": 999}).text_scale_percent == 150
    assert AppConfig.from_dict({"text_scale_percent": 10}).text_scale_percent == 85
    assert AppConfig.from_dict({"text_scale_percent": "big"}).text_scale_percent == 100
    assert AppConfig.from_dict({"density": "cozy"}).density == "comfortable"
    assert AppConfig.from_dict({"density": "compact"}).density == "compact"
    assert AppConfig.from_dict({"font_family": "comic-sans"}).font_family == "atkinson"
    assert AppConfig.from_dict({"font_family": "system"}).font_family == "system"
    assert AppConfig.from_dict({"theme": "contrast"}).theme == "contrast"


def test_default_config_path_is_per_user():
    p = default_config_path()
    assert p.name == "config.toml"
    assert "steadyclick" in str(p).lower()
