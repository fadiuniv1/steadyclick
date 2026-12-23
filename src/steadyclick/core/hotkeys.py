"""Global hotkeys via pynput, with a human-readable spec format.

Human spec examples: ``F6``, ``F12``, ``Ctrl+Shift+Q``, ``Alt+F4``.
pynput spec examples: ``<f6>``, ``<ctrl>+<shift>+q``.
"""

from __future__ import annotations

import contextlib
import re
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass

_MODIFIERS = {
    "ctrl": ("Ctrl", "<ctrl>"),
    "control": ("Ctrl", "<ctrl>"),
    "shift": ("Shift", "<shift>"),
    "alt": ("Alt", "<alt>"),
    "cmd": ("Meta", "<cmd>"),
    "meta": ("Meta", "<cmd>"),
    "win": ("Meta", "<cmd>"),
    "super": ("Meta", "<cmd>"),
}
_MODIFIER_ORDER = ("Ctrl", "Shift", "Alt", "Meta")

_NAMED_KEYS = {
    "space": ("Space", "<space>"),
    "esc": ("Esc", "<esc>"),
    "escape": ("Esc", "<esc>"),
    "enter": ("Enter", "<enter>"),
    "tab": ("Tab", "<tab>"),
    "backspace": ("Backspace", "<backspace>"),
    "delete": ("Delete", "<delete>"),
    "insert": ("Insert", "<insert>"),
    "home": ("Home", "<home>"),
    "end": ("End", "<end>"),
    "pageup": ("PageUp", "<page_up>"),
    "pagedown": ("PageDown", "<page_down>"),
    "up": ("Up", "<up>"),
    "down": ("Down", "<down>"),
    "left": ("Left", "<left>"),
    "right": ("Right", "<right>"),
}


def _split(spec: str) -> tuple[list[str], str]:
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("Hotkey must not be empty.")
    parts = [p.strip() for p in spec.strip().split("+") if p.strip() != ""]
    if len(parts) != len(spec.strip().split("+")) or not parts:
        raise ValueError(f"Invalid hotkey: {spec!r}")
    modifiers: list[str] = []
    for part in parts[:-1]:
        entry = _MODIFIERS.get(part.lower())
        if entry is None:
            raise ValueError(f"Unknown modifier {part!r} in hotkey {spec!r}.")
        if entry[0] not in modifiers:
            modifiers.append(entry[0])
    return modifiers, parts[-1]


def _parse_key(token: str) -> tuple[str, str]:
    lower = token.lower()
    if re.fullmatch(r"f\d{1,2}", lower):
        number = int(lower[1:])
        if 1 <= number <= 24:
            return f"F{number}", f"<f{number}>"
        raise ValueError(f"Unknown function key: {token!r}")
    if lower in _NAMED_KEYS:
        return _NAMED_KEYS[lower]
    if len(token) == 1 and token.isprintable() and token not in "+":
        return token.upper(), token.lower()
    raise ValueError(f"Unknown key: {token!r}")


def normalize_hotkey(spec: str) -> str:
    """Canonical human form, e.g. ``Ctrl+Shift+Q`` or ``F6``."""
    modifiers, token = _split(spec)
    label, _ = _parse_key(token)
    ordered = [m for m in _MODIFIER_ORDER if m in modifiers]
    return "+".join([*ordered, label])


def human_to_pynput(spec: str) -> str:
    modifiers, token = _split(spec)
    _, pynput_key = _parse_key(token)
    parts: list[str] = []
    for name in _MODIFIER_ORDER:
        if name in modifiers:
            parts.append(
                {"Ctrl": "<ctrl>", "Shift": "<shift>", "Alt": "<alt>", "Meta": "<cmd>"}[name]
            )
    parts.append(pynput_key)
    return "+".join(parts)


@dataclass(frozen=True, slots=True)
class HotkeyBindings:
    toggle: str = "F6"
    panic: str = "F12"
    slower: str = "F7"
    faster: str = "F8"
    reset: str = "F9"
    quit: str = "Ctrl+Shift+Q"
    macro_run: str = "F10"
    macro_stop: str = "F11"

    def __post_init__(self) -> None:
        object.__setattr__(self, "toggle", normalize_hotkey(self.toggle))
        object.__setattr__(self, "panic", normalize_hotkey(self.panic))
        object.__setattr__(self, "slower", normalize_hotkey(self.slower))
        object.__setattr__(self, "faster", normalize_hotkey(self.faster))
        object.__setattr__(self, "reset", normalize_hotkey(self.reset))
        object.__setattr__(self, "quit", normalize_hotkey(self.quit))
        object.__setattr__(self, "macro_run", normalize_hotkey(self.macro_run))
        object.__setattr__(self, "macro_stop", normalize_hotkey(self.macro_stop))
        self.validate()

    def validate(self) -> None:
        values = self.as_dict()
        seen: dict[str, str] = {}
        for action, spec in values.items():
            if spec in seen:
                raise ValueError(
                    f"Hotkey {spec} is assigned to both '{seen[spec]}' and '{action}'."
                )
            seen[spec] = action
        if not self.panic:
            raise ValueError("An emergency-stop hotkey is required.")

    def as_dict(self) -> dict[str, str]:
        return {
            "toggle": self.toggle,
            "panic": self.panic,
            "slower": self.slower,
            "faster": self.faster,
            "reset": self.reset,
            "quit": self.quit,
            "macro_run": self.macro_run,
            "macro_stop": self.macro_stop,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> HotkeyBindings:
        if not data:
            return cls()
        defaults = cls.__dataclass_fields__  # type: ignore[attr-defined]
        kwargs = {}
        for name in defaults:
            if name in data and data[name]:
                kwargs[name] = str(data[name])
        return cls(**kwargs)

    def to_pynput_spec(self) -> dict[str, str]:
        return {human_to_pynput(spec): action for action, spec in self.as_dict().items()}


def _default_listener_factory(spec: dict, callbacks: dict):
    from pynput import keyboard  # imported lazily, at registration time

    return keyboard.GlobalHotKeys({k: callbacks[v] for k, v in spec.items()})


class HotkeyManager:
    """Owns one global-hotkey listener. Registration is all-or-nothing."""

    def __init__(
        self,
        bindings: HotkeyBindings,
        callbacks: dict[str, Callable[[], None]],
        listener_factory: Callable[[dict, dict], object] | None = None,
    ) -> None:
        self._bindings = bindings
        self._callbacks = callbacks
        self._factory = listener_factory or _default_listener_factory
        self._lock = threading.Lock()
        self.listener = None

    @property
    def bindings(self) -> HotkeyBindings:
        return self._bindings

    def register(self) -> list[str]:
        errors: list[str] = []
        with self._lock:
            self._stop_locked()
            spec = self._bindings.to_pynput_spec()
            try:
                listener = self._factory(spec, self._callbacks)
                listener.start()
            except Exception as exc:  # conflict, permission, unsupported platform
                errors.append(f"Could not register hotkeys: {exc}")
                with suppress(Exception):
                    listener.stop()  # type: ignore[union-attr]
                self.listener = None
                return errors
            self.listener = listener
            return errors

    def rebind(self, bindings: HotkeyBindings) -> list[str]:
        with self._lock:
            previous = self._bindings
            self._bindings = bindings
        errors = self.register()
        if errors:
            # Restore the previously working bindings.
            with self._lock:
                self._bindings = previous
            self.register()
            return errors + ["Previous hotkeys were restored."]
        return errors

    def _stop_locked(self) -> None:
        if self.listener is not None:
            with contextlib.suppress(Exception):
                self.listener.stop()
            self.listener = None

    def unregister_all(self) -> None:
        with self._lock:
            self._stop_locked()


def _default_hold_factory(on_press, on_release):
    from pynput import keyboard  # imported lazily, at registration time

    return keyboard.Listener(on_press=on_press, on_release=on_release)


_MODIFIER_TOKENS = {"<ctrl>", "<shift>", "<alt>", "<cmd>"}


class HoldHotkey:
    """Press-and-hold hotkey: fires on_press while held, on_release on key-up.

    Matches a human spec like ``F6`` or ``Ctrl+Shift+Q`` against raw
    keyboard events (duck-typed: objects with `.name` for special keys or
    `.char` for character keys, which covers pynput Key/KeyCode).
    """

    def __init__(
        self,
        spec: str,
        on_press: Callable[[], None],
        on_release: Callable[[], None],
        listener_factory=None,
    ) -> None:
        self._on_press_cb = on_press
        self._on_release_cb = on_release
        self._factory = listener_factory or _default_hold_factory
        self._pressed_modifiers: set[str] = set()
        self._listener = None
        self._apply_spec(normalize_hotkey(spec))

    @property
    def spec(self) -> str:
        return self._spec

    def _apply_spec(self, canonical: str) -> None:
        parts = human_to_pynput(canonical).split("+")
        self._spec = canonical
        self._modifiers = {p for p in parts[:-1] if p in _MODIFIER_TOKENS}
        self._key_token = parts[-1]
        self._pressed_modifiers.clear()

    @staticmethod
    def _token_for(key) -> str | None:
        name = getattr(key, "name", None)
        if isinstance(name, str) and name:
            return f"<{name}>"
        char = getattr(key, "char", None)
        if isinstance(char, str) and char:
            return char.lower()
        return None

    @staticmethod
    def _modifier_token_for(key) -> str | None:
        name = getattr(key, "name", None)
        if not isinstance(name, str) or not name:
            return None
        lowered = name.lower()
        if lowered.startswith("ctrl"):
            return "<ctrl>"
        if lowered.startswith("shift"):
            return "<shift>"
        if lowered.startswith("alt"):
            return "<alt>"
        if lowered.startswith(("cmd", "meta", "win", "super")):
            return "<cmd>"
        return None

    def _handle_press(self, key) -> None:
        modifier = self._modifier_token_for(key)
        if modifier is not None and modifier in self._modifiers:
            self._pressed_modifiers.add(modifier)
            return
        if self._token_for(key) == self._key_token and self._modifiers <= self._pressed_modifiers:
            self._on_press_cb()

    def _handle_release(self, key) -> None:
        modifier = self._modifier_token_for(key)
        if modifier is not None and modifier in self._modifiers:
            self._pressed_modifiers.discard(modifier)
            return
        if self._token_for(key) == self._key_token and self._modifiers <= self._pressed_modifiers:
            self._on_release_cb()

    def register(self) -> list[str]:
        errors: list[str] = []
        try:
            self._listener = self._factory(self._handle_press, self._handle_release)
            self._listener.start()
        except Exception as exc:
            errors.append(f"Could not register hold hotkey: {exc}")
            with suppress(Exception):
                if self._listener is not None:
                    self._listener.stop()
            self._listener = None
            return errors
        return errors

    def rebind(self, spec: str) -> list[str]:
        new_spec = normalize_hotkey(spec)
        if new_spec == self._spec:
            return []
        previous = self._spec
        self.unregister_all()
        self._apply_spec(new_spec)
        errors = self.register()
        if not errors:
            return errors
        self.unregister_all()
        self._apply_spec(previous)
        restore_errors = self.register()
        return errors + restore_errors + ["Previous hotkey was restored."]

    def unregister_all(self) -> None:
        if self._listener is not None:
            with suppress(Exception):
                self._listener.stop()
            self._listener = None
        self._pressed_modifiers.clear()
