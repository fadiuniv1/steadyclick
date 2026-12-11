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


class MacroStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_macros_path()
        self.load_errors: list[str] = []
        self._macros: dict[str, Macro] = {}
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
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
