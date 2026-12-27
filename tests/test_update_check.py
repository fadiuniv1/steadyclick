from __future__ import annotations

import json

from steadyclick import update_check


class _FakeResponse:
    def __init__(self, payload: dict, status: int = 200):
        self._payload = payload
        self.status = status

    def read(self):
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_version_tuple_parses_semver():
    assert update_check._version_tuple("1.22.5") == (1, 22, 5)
    assert update_check._version_tuple("v1.2.3") == (1, 2, 3)
    assert update_check._version_tuple("1.2") == (1, 2)
    assert update_check._version_tuple("garbage") == (0,)


def test_select_exe_asset_prefers_portable_over_setup():
    assets = [
        {"name": "SteadyClick-1.22.5-setup.exe", "browser_download_url": "https://example/setup"},
        {"name": "SteadyClick.exe", "browser_download_url": "https://example/app"},
    ]
    assert update_check._select_exe_asset(assets)["name"] == "SteadyClick.exe"


def test_select_exe_asset_falls_back_to_setup():
    assets = [
        {"name": "SteadyClick-1.22.5-setup.exe", "browser_download_url": "https://example/setup"},
    ]
    assert update_check._select_exe_asset(assets)["name"] == "SteadyClick-1.22.5-setup.exe"


def test_select_setup_asset_prefers_installer():
    assets = [
        {"name": "SteadyClick.exe", "browser_download_url": "https://example/app"},
        {"name": "SteadyClick-1.22.5-setup.exe", "browser_download_url": "https://example/setup"},
    ]
    assert update_check._select_setup_asset(assets)["name"] == "SteadyClick-1.22.5-setup.exe"


def test_check_for_updates_returns_newer_release(monkeypatch):
    payload = {
        "tag_name": "v1.22.6",
        "html_url": "https://example/release",
        "assets": [{"name": "SteadyClick.exe", "browser_download_url": "https://example/app"}],
    }

    def fake_urlopen(req, timeout=0):
        return _FakeResponse(payload)

    monkeypatch.setattr(update_check.urllib.request, "urlopen", fake_urlopen)
    result = update_check.check_for_updates(current_version="1.22.5")
    assert result is not None
    version, url, assets = result
    assert version == "1.22.6"
    assert url == "https://example/release"
    assert assets[0]["name"] == "SteadyClick.exe"


def test_check_for_updates_returns_none_when_up_to_date(monkeypatch):
    payload = {"tag_name": "v1.22.5", "html_url": "https://example/release", "assets": []}

    def fake_urlopen(req, timeout=0):
        return _FakeResponse(payload)

    monkeypatch.setattr(update_check.urllib.request, "urlopen", fake_urlopen)
    assert update_check.check_for_updates(current_version="1.22.5") is None


def test_check_for_updates_returns_none_on_network_error(monkeypatch):
    def fake_urlopen(req, timeout=0):
        raise OSError("offline")

    monkeypatch.setattr(update_check.urllib.request, "urlopen", fake_urlopen)
    assert update_check.check_for_updates(current_version="1.22.5") is None


def test_handle_update_marker_reads_and_removes_marker(tmp_path, monkeypatch):
    monkeypatch.setattr(update_check, "_app_dir", lambda: tmp_path)
    marker = tmp_path / update_check.UPDATE_MARKER
    marker.write_text("updated_to_1.22.5", encoding="utf-8")

    assert update_check.handle_update_marker() == "1.22.5"
    assert not marker.exists()


def test_handle_update_marker_returns_none_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(update_check, "_app_dir", lambda: tmp_path)
    assert update_check.handle_update_marker() is None


def test_apply_update_raises_when_not_frozen(monkeypatch):
    monkeypatch.setattr(update_check.sys, "frozen", False, raising=False)
    try:
        update_check.apply_update("9.9.9", "https://example/release", [])
    except RuntimeError as exc:
        assert "packaged app" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")
