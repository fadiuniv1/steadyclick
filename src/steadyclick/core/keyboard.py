"""Keyboard adapters for macro key taps. Tests inject a fake."""

from __future__ import annotations

from contextlib import suppress
from typing import Protocol

from steadyclick.core.hotkeys import human_to_pynput, normalize_hotkey


class Keyboard(Protocol):
    def tap(self, spec: str) -> None: ...
    def press(self, spec: str) -> None: ...
    def release(self, spec: str) -> None: ...
    def release_all(self) -> None: ...


_MODIFIERS = {
    "<ctrl>": "ctrl",
    "<shift>": "shift",
    "<alt>": "alt",
    "<cmd>": "cmd",
}


class PynputKeyboard:
    def __init__(self) -> None:
        from pynput.keyboard import Controller, Key

        self._controller = Controller()
        self._key_ns = Key

    def _resolve(self, token: str):
        if token.startswith("<") and token.endswith(">"):
            name = token[1:-1]
            return getattr(self._key_ns, name)
        return token

    def _parts(self, spec: str):
        canonical = normalize_hotkey(spec)
        parts = human_to_pynput(canonical).split("+")
        modifiers = [self._resolve(p) for p in parts[:-1] if p in _MODIFIERS]
        key = self._resolve(parts[-1])
        return modifiers, key

    def press(self, spec: str) -> None:
        modifiers, key = self._parts(spec)
        controller = self._controller
        pressed: list = []
        try:
            for modifier in modifiers:
                controller.press(modifier)
                pressed.append(modifier)
            controller.press(key)
        except Exception:
            for item in reversed(pressed):
                with suppress(Exception):
                    controller.release(item)
            raise

    def release(self, spec: str) -> None:
        modifiers, key = self._parts(spec)
        controller = self._controller
        with suppress(Exception):
            controller.release(key)
        for modifier in reversed(modifiers):
            with suppress(Exception):
                controller.release(modifier)

    def tap(self, spec: str) -> None:
        self.press(spec)
        self.release(spec)

    def release_all(self) -> None:
        # Best effort: releasing every modifier/key we might hold.
        controller = self._controller
        for name in ("ctrl", "shift", "alt", "cmd"):
            with suppress(Exception):
                controller.release(getattr(self._key_ns, name))


def create_keyboard() -> Keyboard:
    return PynputKeyboard()
