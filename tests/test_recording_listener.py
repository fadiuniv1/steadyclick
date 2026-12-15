from types import SimpleNamespace

import steadyclick.core.recording as recording_mod
from steadyclick.core.macro import ClickStep, KeyStep
from steadyclick.core.recording import Recorder
from steadyclick.core.state import MouseButton as Btn


class FakeListener:
    def __init__(self, mouse_cb, key_cb):
        self.mouse_cb = mouse_cb
        self.key_cb = key_cb
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


def _factory_into(made):
    def factory(mouse_cb, key_cb):
        listener = FakeListener(mouse_cb, key_cb)
        made["listener"] = listener
        return [listener]

    return factory


def _rig(monkeypatch, **kw):
    monkeypatch.setattr(recording_mod, "_screen_scale_at", lambda x, y, fallback=1.0: 1.25)
    made = {}
    recorder = Recorder(listener_factory=_factory_into(made), **kw)
    return recorder, made


def _btn(name):
    return SimpleNamespace(name=name)


def test_recorder_click_literal_coordinates_converted(monkeypatch):
    recorder, made = _rig(monkeypatch)
    assert recorder.start() is True
    cb = made["listener"].mouse_cb
    # Physical (1000, 500) at 1.25 scale -> logical (800, 400).
    cb["click"](1000, 500, _btn("left"), True)
    cb["click"](1000, 500, _btn("left"), False)
    result = recorder.stop()
    assert result.steps == (ClickStep(Btn.LEFT, x=800, y=400),)
    assert made["listener"].stopped is True
    assert recorder.is_recording is False


def test_recorder_characters_dropped_special_keys_kept(monkeypatch):
    recorder, made = _rig(monkeypatch)
    recorder.start()
    key_cb = made["listener"].key_cb
    key_cb["press"](SimpleNamespace(name=None, char="a"))
    key_cb["press"](SimpleNamespace(name="f5", char=None))
    key_cb["press"](SimpleNamespace(name="enter", char=None))
    result = recorder.stop()
    assert result.skipped_char_events == 1
    assert KeyStep("F5") in result.steps
    assert KeyStep("Enter") in result.steps


def test_recorder_modifier_combo_special_key(monkeypatch):
    recorder, made = _rig(monkeypatch)
    recorder.start()
    key_cb = made["listener"].key_cb
    key_cb["press"](SimpleNamespace(name="ctrl_l", char=None))
    key_cb["press"](SimpleNamespace(name="shift", char=None))
    key_cb["press"](SimpleNamespace(name="f6", char=None))
    result = recorder.stop()
    assert KeyStep("Ctrl+Shift+F6") in result.steps


def test_recorder_excluded_app_events_skipped(monkeypatch):
    recorder, made = _rig(
        monkeypatch,
        excluded_apps={"secret.exe"},
        foreground_app=lambda: "SECRET.EXE",
    )
    recorder.start()
    made["listener"].mouse_cb["click"](100, 100, _btn("left"), True)
    made["listener"].mouse_cb["click"](100, 100, _btn("left"), False)
    result = recorder.stop()
    assert result.steps == ()
    assert recorder.skipped_excluded == 2


def test_recorder_discards_buffer(monkeypatch):
    recorder, made = _rig(monkeypatch)
    recorder.start()
    made["listener"].mouse_cb["click"](10, 10, _btn("left"), True)
    assert recorder.event_count == 1
    recorder.discard()
    assert recorder.is_recording is False
    assert recorder.event_count == 0


def test_recorder_event_cap_auto_stops(monkeypatch):
    recorder, made = _rig(monkeypatch, max_events=2)
    recorder.start()
    cb = made["listener"].mouse_cb
    for _ in range(3):
        cb["click"](10, 10, _btn("left"), True)
    assert recorder.is_recording is False  # auto-stopped at cap
    recorder.stop()
    assert recorder.event_count == 0  # buffer consumed by stop()


def test_pill_refresh_and_buttons(qtbot):
    from steadyclick.ui.recording_pill import RecordingPill

    class StubRecorder:
        is_recording = True
        event_count = 42

        def elapsed_s(self):
            return 75.0

    pill = RecordingPill()
    qtbot.addWidget(pill)
    pill.attach(StubRecorder())
    pill.refresh_stats()
    assert "1:15" in pill.label.text()
    assert "42" in pill.label.text()

    seen = []
    pill.stop_requested.connect(lambda: seen.append("stop"))
    pill.discard_button.click()
    pill.stop_button.click()
    assert seen == ["stop"]


def test_stop_result_carries_skipped_excluded_count(monkeypatch):
    fg = {"name": "1password.exe"}
    recorder, made = _rig(
        monkeypatch, excluded_apps={"1password.exe"}, foreground_app=lambda: fg["name"]
    )
    recorder.start()
    cb = made["listener"].mouse_cb
    cb["click"](10, 10, _btn("left"), True)  # excluded
    fg["name"] = "notepad.exe"
    cb["click"](20, 20, _btn("left"), True)
    cb["click"](20, 20, _btn("left"), False)
    result = recorder.stop()
    assert result.skipped_excluded == 1
    assert len(result.steps) == 1
