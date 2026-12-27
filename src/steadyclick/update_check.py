"""GitHub auto-update checker for SteadyClick.

Checks GitHub releases for a newer version. Designed for the packaged/frozen
app; safe to import in source/dev runs (network errors are swallowed).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

GITHUB_REPO = "fadiuniv1/steadyclick"
UPDATE_TIMEOUT = 15  # seconds
UPDATE_MARKER = ".update_marker"


def _version_tuple(value: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in value.strip().lstrip("v").split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        if digits:
            parts.append(int(digits))
    return tuple(parts) or (0,)


def _program_files_dir() -> str:
    return os.environ.get("PROGRAMFILES") or os.environ.get("PROGRAMFILES(X86)") or ""


def is_installed_version() -> bool:
    """True when running as a frozen exe installed under Program Files."""
    program_files = _program_files_dir()
    exe = str(getattr(sys, "executable", "") or "")
    return bool(
        getattr(sys, "frozen", False)
        and program_files
        and exe.lower().startswith(program_files.lower())
        and "steadyclick" in exe.lower()
    )


def _current_version() -> str:
    try:
        from steadyclick import __version__

        return str(__version__)
    except Exception:
        return "0"


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def check_for_updates(
    *, repo: str = GITHUB_REPO, current_version: str | None = None, timeout: int = UPDATE_TIMEOUT
) -> tuple[str, str, list[dict]] | None:
    """Return (latest_version, release_url, assets) when a newer release exists."""
    try:
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "SteadyClick-Update/1.0")
        req.add_header("Accept", "application/vnd.github+json")
        with urllib.request.urlopen(req, timeout=timeout) as response:
            if getattr(response, "status", 200) != 200:
                return None
            data = json.loads(response.read().decode("utf-8"))
        latest_tag = str(data.get("tag_name", "") or "")
        if not latest_tag:
            return None
        latest_version = latest_tag.lstrip("v")
        current = (current_version or _current_version()).lstrip("v")
        if _version_tuple(latest_version) <= _version_tuple(current):
            return None
        release_url = str(data.get("html_url", "") or "")
        assets = data.get("assets", []) or []
        if not isinstance(assets, list):
            assets = []
        return latest_version, release_url, assets
    except Exception:
        return None


def _select_exe_asset(assets: list[dict]) -> dict | None:
    # Prefer the portable/app exe for in-place auto-update (not the installer).
    candidates: list[dict] = []
    for asset in assets:
        name = str(asset.get("name", "") or "")
        lower = name.lower()
        if lower.endswith(".exe") and "steadyclick" in lower:
            candidates.append(asset)
    for asset in candidates:
        name = str(asset.get("name", "") or "").lower()
        if "setup" not in name and "installer" not in name:
            return asset
    if candidates:
        return candidates[0]
    for asset in assets:
        name = str(asset.get("name", "") or "")
        if name.lower().endswith(".exe"):
            return asset
    return None


def _select_setup_asset(assets: list[dict]) -> dict | None:
    # Prefer installer/setup exe (used for Program Files installs).
    candidates: list[dict] = []
    for asset in assets:
        name = str(asset.get("name", "") or "")
        lower = name.lower()
        if lower.endswith(".exe") and "steadyclick" in lower:
            candidates.append(asset)
    for asset in candidates:
        name = str(asset.get("name", "") or "").lower()
        if "setup" in name or "installer" in name:
            return asset
    return None


def apply_update(latest_version: str, _release_url: str, assets: list[dict]) -> bool:
    """Download and apply a release update for a frozen executable.

    - Program Files (installed) builds: download the Setup installer and
      launch it (the installer handles elevation/replacement), then the
      caller should quit.
    - Portable frozen builds: download the portable exe and replace the
      current executable in place, then the caller restarts.

    Raises RuntimeError with a user-facing reason on failure.
    """
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Auto-update is only available in the packaged app.")

    if is_installed_version():
        setup_asset = _select_setup_asset(assets) or _select_exe_asset(assets)
        if not setup_asset:
            raise RuntimeError("No installer asset found in the latest release.")
        download_url = str(setup_asset.get("browser_download_url", "") or "")
        if not download_url:
            raise RuntimeError("Installer download URL is missing.")
        name = str(setup_asset.get("name", "") or f"SteadyClick_{latest_version}_setup.exe")
        tmp_path = Path(tempfile.gettempdir()) / name
        req = urllib.request.Request(download_url)
        req.add_header("User-Agent", "SteadyClick-Update/1.0")
        with (
            urllib.request.urlopen(req, timeout=UPDATE_TIMEOUT) as response,
            tmp_path.open("wb") as fh,
        ):
            shutil.copyfileobj(response, fh)
        # Launch installer; it will request elevation if needed.
        os.startfile(str(tmp_path))  # noqa: S606 - launching trusted release asset chosen by user action
        return True

    exe_dir = _app_dir()
    old_exe = Path(sys.executable).resolve()
    backup_exe = old_exe.with_suffix(old_exe.suffix + ".bak")
    marker_path = exe_dir / UPDATE_MARKER

    exe_asset = _select_exe_asset(assets)
    if not exe_asset:
        raise RuntimeError("No portable app asset found in the latest release.")
    download_url = str(exe_asset.get("browser_download_url", "") or "")
    if not download_url:
        raise RuntimeError("Update download URL is missing.")

    tmp_path = Path(tempfile.gettempdir()) / f"SteadyClick_{latest_version}.exe"
    try:
        req = urllib.request.Request(download_url)
        req.add_header("User-Agent", "SteadyClick-Update/1.0")
        with (
            urllib.request.urlopen(req, timeout=UPDATE_TIMEOUT) as response,
            tmp_path.open("wb") as fh,
        ):
            shutil.copyfileobj(response, fh)

        if old_exe.exists():
            if backup_exe.exists():
                backup_exe.unlink()
            old_exe.replace(backup_exe)
        shutil.move(str(tmp_path), str(old_exe))
        marker_path.write_text(f"updated_to_{latest_version}", encoding="utf-8")
        return True
    except Exception:
        import contextlib

        with contextlib.suppress(Exception):
            if tmp_path.exists():
                tmp_path.unlink()
        if backup_exe.exists() and not old_exe.exists():
            with contextlib.suppress(Exception):
                backup_exe.replace(old_exe)
        raise


def handle_update_marker() -> str | None:
    """Consume the update marker left by a previous update, if present."""
    marker_path = _app_dir() / UPDATE_MARKER
    if not marker_path.exists():
        return None
    content = ""
    import contextlib

    with contextlib.suppress(Exception):
        content = marker_path.read_text(encoding="utf-8").strip()
    with contextlib.suppress(Exception):
        marker_path.unlink()
    prefix = "updated_to_"
    if content.startswith(prefix):
        return content[len(prefix) :]
    return content or None
