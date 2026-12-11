"""Named macro profiles stored per-user as JSON (local only, never synced).

Same discipline as config storage: atomic writes, corrupt files are backed
up and skipped per-profile, and loading never has side effects beyond
reading. Key specs inside profiles are user-authored data; they are never
logged.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from steadyclick.core.config import default_config_path
from steadyclick.core.macro import Macro

_FORMAT_VERSION = 1


def default_macros_path() -> Path:
    return default_config_path().parent / "macros.json"


def _clamp_box_region(region) -> tuple[int, int, int, int]:
    """Validate+clamp an (x, y, w, h) box; raises ValueError when malformed."""
    try:
        x, y, w, h = region
    except Exception:
        raise ValueError(f"Box region must be (x, y, width, height), got {region!r}.") from None
    values = []
    for value in (x, y, w, h):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Box region values must be numbers, got {region!r}.")
        values.append(int(value))
    return (
        max(0, min(100_000, values[0])),
        max(0, min(100_000, values[1])),
        max(1, min(100_000, values[2])),
        max(1, min(100_000, values[3])),
    )


class MacroStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_macros_path()
        self.load_errors: list[str] = []
        self._macros: dict[str, Macro] = {}
        self._boxes: dict[str, tuple[int, int, int, int]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.load_errors.append(
                f"Your macros file could not be read ({exc}); no profiles were loaded."
            )
            try:
                backup = self.path.with_suffix(".json.bak")
                if not backup.exists():
                    backup.write_bytes(self.path.read_bytes())
            except OSError:
                pass
            return
        entries = data.get("macros") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            self.load_errors.append(
                "Your macros file has an unexpected format; no profiles were loaded."
            )
            return
        for entry in entries:
            try:
                macro = Macro.from_dict(entry)
            except Exception as exc:
                name = entry.get("name") if isinstance(entry, dict) else "?"
                self.load_errors.append(f"Skipped macro profile '{name}': {exc}")
                continue
            if macro.name:
                self._macros[macro.name] = macro
        boxes = data.get("boxes") if isinstance(data, dict) else None
        if isinstance(boxes, dict):
            for name, region in boxes.items():
                try:
                    self._boxes[str(name)] = _clamp_box_region(region)
                except Exception as exc:
                    self.load_errors.append(f"Skipped scan box '{name}': {exc}")

    # -- named scan boxes -----------------------------------------------------------
    def list_box_names(self) -> list[str]:
        return sorted(self._boxes)

    def get_box(self, name: str) -> tuple[int, int, int, int] | None:
        return self._boxes.get(name)

    def save_box(self, name: str, region) -> None:
        clean = str(name).strip()
        if not clean:
            raise ValueError("Box name must not be empty.")
        self._boxes[clean] = _clamp_box_region(region)
        self._write()

    def delete_box(self, name: str) -> bool:
        if name not in self._boxes:
            return False
        del self._boxes[name]
        self._write()
        return True

    def list_names(self) -> list[str]:
        return sorted(self._macros)

    def get(self, name: str) -> Macro | None:
        return self._macros.get(name)

    def save(self, macro: Macro) -> None:
        self._macros[macro.name] = macro
        self._write()

    def delete(self, name: str) -> bool:
        if name not in self._macros:
            return False
        del self._macros[name]
        self._write()
        return True

    def _write(self) -> None:
        payload = {
            "version": _FORMAT_VERSION,
            "macros": [self._macros[name].to_dict() for name in sorted(self._macros)],
            "boxes": {name: list(self._boxes[name]) for name in sorted(self._boxes)},
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
