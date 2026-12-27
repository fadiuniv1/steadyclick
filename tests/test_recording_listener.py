from types import SimpleNamespace

import steadyclick.core.recording as recording_mod
from steadyclick.core.macro import ClickStep, KeyStep
from steadyclick.core.recording import (
    DEFAULT_MAX_DURATION_S,
    DEFAULT_MAX_STEPS,
    MAX_DURATION_S,
    Recorder,
)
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


class FakeTimer:
    def __init__(self, interval, callback):
        self.interval = interval
        self.callback = callback
        self.cancelled = False

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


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


def test_recorder_default_duration_cap_is_60s_and_hard_max_5min():
    recorder = Recorder()
    assert recorder._max_duration_s == DEFAULT_MAX_DURATION_S == 60.0
    assert MAX_DURATION_S == 300.0
    assert recorder._max_events == DEFAULT_MAX_STEPS == 10000


def test_recorder_max_duration_s_clamps_to_5min():
    recorder = Recorder(max_duration_s=400)
    assert recorder._max_duration_s == MAX_DURATION_S


def test_recorder_duration_cap_uses_timer(monkeypatch):
    timers = []

    def factory(interval, callback):
        timer = FakeTimer(interval, callback)
        timers.append(timer)
        return timer

    recorder, made = _rig(monkeypatch, max_duration_s=1.0, timer_factory=factory)
    assert recorder.start() is True
    assert len(timers) == 1
    assert timers[0].interval == 1.0
    timers[0].callback()
    assert recorder.is_recording is False


def test_recorder_event_cap_auto_stops_at_cap(monkeypatch):
    recorder, made = _rig(monkeypatch, max_events=2)
    recorder.start()
    cb = made["listener"].mouse_cb
    cb["click"](10, 10, _btn("left"), True)
    cb["click"](10, 10, _btn("left"), False)
    assert recorder.is_recording is False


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


def test_pill_refresh_shows_exclusion_note(qtbot):
    from steadyclick.ui.recording_pill import RecordingPill

    class StubRecorder:
        is_recording = True
        event_count = 3

        def elapsed_s(self):
            return 5.0

        def is_excluded(self):
            return True

    pill = RecordingPill()
    qtbot.addWidget(pill)
    pill.attach(StubRecorder())
    pill.refresh_stats()
    assert "excluded app" in pill.label.text()
    assert "0:05" in pill.label.text()
    assert "3" in pill.label.text()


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
