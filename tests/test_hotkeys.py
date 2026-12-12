import pytest

from steadyclick.core.hotkeys import (
    HotkeyBindings,
    HotkeyManager,
    human_to_pynput,
    normalize_hotkey,
)


def test_function_keys():
    assert human_to_pynput("F6") == "<f6>"
    assert human_to_pynput("f12") == "<f12>"


def test_modifier_combos():
    assert human_to_pynput("Ctrl+Shift+Q") == "<ctrl>+<shift>+q"
    assert human_to_pynput("ctrl+shift+q") == "<ctrl>+<shift>+q"
    assert human_to_pynput("Alt+F4") == "<alt>+<f4>"


def test_normalize_canonical_form():
    assert normalize_hotkey("ctrl+shift+q") == "Ctrl+Shift+Q"
    assert normalize_hotkey("f6") == "F6"
    assert normalize_hotkey("shift+ctrl+q") == "Ctrl+Shift+Q"


@pytest.mark.parametrize("bad", ["", "Ctrl+", "++", "F99", "BananaKey", "Ctrl+Shift"])
def test_invalid_hotkeys_rejected(bad):
    with pytest.raises(ValueError):
        human_to_pynput(bad)


def test_default_bindings():
    b = HotkeyBindings()
    assert (b.toggle, b.panic, b.slower, b.faster, b.reset, b.quit) == (
        "F6",
        "F12",
        "F7",
        "F8",
        "F9",
        "Ctrl+Shift+Q",
    )


class FakeListener:
    def __init__(self, spec, callbacks):
        self.spec = spec
        self.callbacks = callbacks
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop()
        return False


def test_manager_registers_all_and_unregisters():
    made = {}

    def factory(spec, callbacks):
        # Mirror the real factory: translate action names to pynput specs.
        translated = {k: callbacks[v] for k, v in spec.items()}
        listener = FakeListener(spec, translated)
        made["l"] = listener
        return listener

    fired = []
    mgr = HotkeyManager(
        HotkeyBindings(),
        {
            "toggle": lambda: fired.append("toggle"),
            "panic": lambda: fired.append("panic"),
            "slower": lambda: fired.append("slower"),
            "faster": lambda: fired.append("faster"),
            "reset": lambda: fired.append("reset"),
            "quit": lambda: fired.append("quit"),
        },
        listener_factory=factory,
    )
    errors = mgr.register()
    assert errors == []
    listener = made["l"]
    assert listener.started
    assert set(listener.spec) == {"<f6>", "<f12>", "<f7>", "<f8>", "<f9>", "<ctrl>+<shift>+q"}
    listener.callbacks["<f12>"]()
    assert fired == ["panic"]
    mgr.unregister_all()
    assert listener.stopped
    mgr.unregister_all()  # idempotent


class _FakeKey:
    def __init__(self, name=None, char=None):
        self.name = name
        self.char = char


class _FakeHoldListener:
    def __init__(self, on_press, on_release):
        self.on_press = on_press
        self.on_release = on_release
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


def _hold_rig(spec="F6"):
    from steadyclick.core.hotkeys import HoldHotkey

    made = {}
    events = []

    def factory(on_press, on_release):
        listener = _FakeHoldListener(on_press, on_release)
        made["listener"] = listener
        return listener

    hold = HoldHotkey(
        spec,
        on_press=lambda: events.append("press"),
        on_release=lambda: events.append("release"),
        listener_factory=factory,
    )
    return hold, made, events


def test_hold_hotkey_press_release_single_key():
    hold, made, events = _hold_rig("F6")
    assert hold.register() == []
    listener = made["listener"]
    assert listener.started
    listener.on_press(_FakeKey(name="f6"))
    listener.on_press(_FakeKey(name="f7"))  # wrong key ignored
    listener.on_release(_FakeKey(name="f6"))
    assert events == ["press", "release"]
    hold.unregister_all()
    assert listener.stopped
    hold.unregister_all()  # idempotent


def test_hold_hotkey_modifier_combo():
    hold, made, events = _hold_rig("Ctrl+Shift+Q")
    hold.register()
    listener = made["listener"]
    listener.on_press(_FakeKey(char="q"))  # modifiers not held yet: ignored
    listener.on_press(_FakeKey(name="ctrl_l"))
    listener.on_press(_FakeKey(name="shift"))
    listener.on_press(_FakeKey(char="Q"))
    listener.on_release(_FakeKey(char="Q"))
    listener.on_release(_FakeKey(name="ctrl_l"))
    listener.on_release(_FakeKey(name="shift"))
    assert events == ["press", "release"]


def test_hold_hotkey_registration_failure_is_reported():
    from steadyclick.core.hotkeys import HoldHotkey

    class Boom:
        def start(self):
            raise RuntimeError("no x display")

        def stop(self):
            pass

    hold = HoldHotkey("F6", lambda: None, lambda: None, listener_factory=lambda p, r: Boom())
    errors = hold.register()
    assert errors
    hold.unregister_all()  # safe after failure


def test_manager_rolls_back_on_registration_failure():
    class Boom:
        def start(self):
            raise RuntimeError("already registered by another app")

        def stop(self):
            pass

    mgr = HotkeyManager(HotkeyBindings(), {}, listener_factory=lambda s, c: Boom())
    errors = mgr.register()
    assert errors
    assert mgr.listener is None
