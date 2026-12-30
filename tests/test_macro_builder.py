import pytest

from fakes import FakeKeyboard, FakeMouse, FakeScreen
from steadyclick.core.macro import (
    ClickStep,
    DelayStep,
    FindColorStep,
    KeyStep,
    MacroRunner,
    MoveStep,
)
from steadyclick.core.pixels import ScreenFrame
from steadyclick.core.profiles import MacroStore
from steadyclick.core.state import MouseButton
from steadyclick.ui.macro_builder import MacroBuilderDialog


@pytest.fixture
def builder(qtbot, tmp_path):
    mouse = FakeMouse()
    runner = MacroRunner(mouse, FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    store = MacroStore(tmp_path / "macros.json")
    dialog = MacroBuilderDialog(
        steps=[ClickStep(), DelayStep(250)],
        runner=runner,
        store=store,
        pick_region=lambda: None,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, runner, store, mouse


def _select(dialog, row):
    dialog.step_list.setCurrentRow(row)


def test_lists_existing_steps_with_icons(builder):
    dialog, *_ = builder
    assert dialog.step_list.count() == 2
    assert "Click left" in dialog.step_list.item(0).text()
    assert "Wait 250 ms" in dialog.step_list.item(1).text()


def test_gallery_adds_each_step_type(builder):
    dialog, *_ = builder
    dialog.add_fixed_button.click()
    dialog.add_find_button.click()
    dialog.add_key_button.click()
    dialog.add_move_button.click()
    dialog.add_click_button.click()
    dialog.add_delay_button.click()
    types = [type(s).__name__ for s in dialog.result_steps()]
    assert types == [
        "ClickStep",
        "DelayStep",
        "ClickStep",
        "FindColorStep",
        "KeyStep",
        "MoveStep",
        "ClickStep",
        "DelayStep",
    ]


def test_inspector_delay_edits_live(builder):
    dialog, *_ = builder
    _select(dialog, 1)
    dialog.delay_spin.setValue(750)
    assert dialog.result_steps()[1] == DelayStep(750)
    assert dialog.result_steps()[0] == ClickStep()  # untouched


def test_inspector_click_button_combo(builder):
    dialog, *_ = builder
    _select(dialog, 0)
    dialog.click_button_combo.setCurrentIndex(dialog.click_button_combo.findData("right"))
    assert dialog.result_steps()[0] == ClickStep(MouseButton.RIGHT)


def test_inspector_fixed_spins(builder):
    dialog, *_ = builder
    dialog.add_fixed_button.click()
    row = len(dialog.result_steps()) - 1
    _select(dialog, row)
    dialog.fixed_x_spin.setValue(120)
    dialog.fixed_y_spin.setValue(340)
    step = dialog.result_steps()[row]
    assert isinstance(step, ClickStep) and (step.x, step.y) == (120, 340)


def test_inspector_key_validates_spec(builder):
    dialog, *_ = builder
    dialog.add_key_button.click()
    row = len(dialog.result_steps()) - 1
    _select(dialog, row)
    dialog.key_edit.setText("ctrl+shift+q")
    dialog.key_edit.editingFinished.emit()
    assert dialog.result_steps()[row] == KeyStep("Ctrl+Shift+Q")

    dialog.key_edit.setText("BananaKey")
    dialog.key_edit.editingFinished.emit()
    # Invalid spec rejected: previous valid step kept, status explains.
    assert dialog.result_steps()[row] == KeyStep("Ctrl+Shift+Q")
    assert dialog.status_label.text() != ""


def test_inspector_move_spins(builder):
    dialog, *_ = builder
    dialog.add_move_button.click()
    row = len(dialog.result_steps()) - 1
    _select(dialog, row)
    dialog.move_x_spin.setValue(11)
    dialog.move_y_spin.setValue(22)
    assert dialog.result_steps()[row] == MoveStep(11, 22)


def test_selection_reloads_inspector_values(builder):
    dialog, *_ = builder
    dialog.add_delay_button.click()  # default 100ms at end
    _select(dialog, 1)
    assert dialog.delay_spin.value() == 250
    _select(dialog, 2)
    assert dialog.delay_spin.value() == 100
    dialog.delay_spin.setValue(999)
    _select(dialog, 1)
    assert dialog.delay_spin.value() == 250  # first delay untouched
    _select(dialog, 2)
    assert dialog.delay_spin.value() == 999


def test_duplicate_and_delete(builder):
    dialog, *_ = builder
    _select(dialog, 1)
    dialog.duplicate_button.click()
    assert dialog.result_steps() == [ClickStep(), DelayStep(250), DelayStep(250)]
    assert dialog.step_list.currentRow() == 2
    dialog.delete_button.click()
    assert dialog.result_steps() == [ClickStep(), DelayStep(250)]


def test_move_up_down_and_drag_sync(builder):
    dialog, *_ = builder
    _select(dialog, 1)
    dialog.move_up_button.click()
    assert isinstance(dialog.result_steps()[0], DelayStep)
    assert dialog.step_list.currentRow() == 0

    # Simulate a drag: move first visible row to the end, then sync.
    item = dialog.step_list.takeItem(0)
    dialog.step_list.insertItem(1, item)
    dialog._sync_from_list()
    assert isinstance(dialog.result_steps()[0], ClickStep)


def test_working_copy_does_not_mutate_caller_list(qtbot, tmp_path):
    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    original = [ClickStep()]
    dialog = MacroBuilderDialog(
        steps=original,
        runner=runner,
        store=MacroStore(tmp_path / "m.json"),
        pick_region=lambda: None,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.add_delay_button.click()
    assert original == [ClickStep()]  # caller's list untouched until accept
    assert len(dialog.result_steps()) == 2


def _steps_dialog(qtbot, tmp_path, steps, clipboard=None):
    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    dialog = MacroBuilderDialog(
        steps=steps,
        runner=runner,
        store=MacroStore(tmp_path / "m.json"),
        pick_region=lambda: None,
        clipboard=clipboard,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def _select_rows(dialog, rows):
    dialog.step_list.clearSelection()
    dialog.step_list.setCurrentRow(rows[0])
    for row in rows:
        dialog.step_list.item(row).setSelected(True)


def test_builder_search_filters_steps(qtbot, tmp_path):
    dialog = _steps_dialog(qtbot, tmp_path, [ClickStep(), DelayStep(250), KeyStep("a")])
    dialog.search_edit.setText("delay")
    assert dialog.step_list.item(0).isHidden() is True
    assert dialog.step_list.item(1).isHidden() is False
    assert dialog.step_list.item(2).isHidden() is True
    dialog.search_edit.setText("")
    assert all(not dialog.step_list.item(i).isHidden() for i in range(3))


def test_builder_search_overrides_section_collapse(qtbot, tmp_path):
    from steadyclick.core.macro import SectionStep

    dialog = _steps_dialog(qtbot, tmp_path, [SectionStep("Alpha"), DelayStep(100), ClickStep()])
    dialog.step_list.setCurrentRow(0)
    dialog.section_toggle_button.click()
    assert dialog.step_list.item(1).isHidden() is True
    dialog.search_edit.setText("delay")
    assert dialog.step_list.item(1).isHidden() is False  # search wins over collapse


def test_builder_batch_delete_and_undo(qtbot, tmp_path):
    steps = [DelayStep(100), ClickStep(), DelayStep(300)]
    dialog = _steps_dialog(qtbot, tmp_path, steps)
    _select_rows(dialog, [0, 2])
    dialog.delete_button.click()
    assert dialog.result_steps() == [ClickStep()]
    dialog.undo_button.click()
    assert dialog.result_steps() == steps


def test_builder_batch_duplicate(qtbot, tmp_path):
    dialog = _steps_dialog(qtbot, tmp_path, [DelayStep(100), ClickStep(), DelayStep(300)])
    _select_rows(dialog, [0, 1])
    dialog.duplicate_button.click()
    assert dialog.result_steps() == [
        DelayStep(100),
        ClickStep(),
        DelayStep(100),
        ClickStep(),
        DelayStep(300),
    ]


def test_builder_batch_move_down_up(qtbot, tmp_path):
    steps = [DelayStep(100), DelayStep(200), DelayStep(300), DelayStep(400)]
    dialog = _steps_dialog(qtbot, tmp_path, steps)
    _select_rows(dialog, [1, 2])
    dialog.move_down_button.click()
    assert [s.ms for s in dialog.result_steps()] == [100, 400, 200, 300]
    dialog.move_up_button.click()
    assert [s.ms for s in dialog.result_steps()] == [100, 200, 300, 400]


def test_builder_copy_paste_across_dialogs(qtbot, tmp_path):
    clipboard = []
    first = _steps_dialog(qtbot, tmp_path, [ClickStep(), DelayStep(111)], clipboard)
    first.step_list.setCurrentRow(1)
    first.copy_button.click()
    second = _steps_dialog(qtbot, tmp_path, [KeyStep("b")], clipboard)
    second.paste_button.click()
    assert second.result_steps() == [KeyStep("b"), DelayStep(111)]
    second.undo_button.click()
    assert second.result_steps() == [KeyStep("b")]


def test_builder_chord_gallery_and_hold_inspector(qtbot, tmp_path):
    from steadyclick.core.macro import ChordStep

    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    dialog = MacroBuilderDialog(
        steps=[], runner=runner, store=MacroStore(tmp_path / "m.json"), pick_region=lambda: None
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.add_chord_button.click()
    assert isinstance(dialog.result_steps()[0], ChordStep)
    dialog.key_edit.setText("ctrl+shift+q")
    dialog.key_edit.editingFinished.emit()
    dialog.chord_hold_spin.setValue(750)
    step = dialog.result_steps()[0]
    assert step == ChordStep("Ctrl+Shift+Q", hold_ms=750)


def test_builder_templates_insert_sequences(qtbot, tmp_path):
    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    dialog = MacroBuilderDialog(
        steps=[], runner=runner, store=MacroStore(tmp_path / "m.json"), pick_region=lambda: None
    )
    qtbot.addWidget(dialog)
    dialog.show()

    dialog.template_click3_button.click()
    assert dialog.result_steps() == [ClickStep(), ClickStep(), ClickStep()]

    dialog.template_wait_find_button.click()
    tail = dialog.result_steps()[-2:]
    assert isinstance(tail[0], DelayStep) and tail[0].ms == 500
    assert isinstance(tail[1], FindColorStep)

    dialog.template_repeat_fixed_button.click()
    tail = dialog.result_steps()[-10:]
    assert len(tail) == 10
    assert all(isinstance(s, ClickStep) and s.is_fixed for s in tail)


def test_builder_duration_estimates(qtbot, tmp_path):
    from steadyclick.core.macro import FindColorStep

    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    steps = [DelayStep(250), ClickStep(), DelayStep(750), FindColorStep()]
    dialog = MacroBuilderDialog(
        steps=steps, runner=runner, store=MacroStore(tmp_path / "m.json"), pick_region=lambda: None
    )
    qtbot.addWidget(dialog)
    dialog.show()
    assert "+250 ms" in dialog.step_list.item(0).text()
    assert "+250 ms" in dialog.step_list.item(1).text()
    assert "+1 s" in dialog.step_list.item(2).text()
    assert "…" in dialog.step_list.item(3).text()


def test_builder_shortcuts_help_and_ctrl_d(qtbot, tmp_path, monkeypatch):
    from PySide6.QtGui import QShortcut

    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    dialog = MacroBuilderDialog(
        steps=[DelayStep(100)],
        runner=runner,
        store=MacroStore(tmp_path / "m.json"),
        pick_region=lambda: None,
    )
    qtbot.addWidget(dialog)
    dialog.show()

    captured = {}
    monkeypatch.setattr(
        "steadyclick.ui.macro_builder.QMessageBox.information",
        staticmethod(lambda parent, title, text, *a, **k: captured.update(text=text)),
    )
    dialog.help_button.click()
    assert "Ctrl+Z" in captured["text"]
    assert "Ctrl+D" in captured["text"]

    dialog.step_list.setCurrentRow(0)
    shortcut = next(s for s in dialog.findChildren(QShortcut) if s.key().toString() == "Ctrl+D")
    shortcut.activated.emit()
    assert dialog.result_steps() == [DelayStep(100), DelayStep(100)]


def test_builder_500_steps_open_and_edit_within_budget(qtbot, tmp_path):
    import time

    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    steps = [DelayStep(100 + (i % 50)) for i in range(500)]
    started = time.monotonic()
    dialog = MacroBuilderDialog(
        steps=steps, runner=runner, store=MacroStore(tmp_path / "m.json"), pick_region=lambda: None
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.step_list.setCurrentRow(250)
    dialog.delay_spin.setValue(999)
    elapsed = time.monotonic() - started
    assert dialog.result_steps()[250] == DelayStep(999)
    assert dialog.step_list.count() == 500
    assert elapsed < 10.0, f"500-step open+edit took {elapsed:.1f}s"


def test_builder_record_button_emits_signal(qtbot, tmp_path):
    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    dialog = MacroBuilderDialog(
        steps=[], runner=runner, store=MacroStore(tmp_path / "m.json"), pick_region=lambda: None
    )
    qtbot.addWidget(dialog)
    dialog.show()
    seen = []
    dialog.record_toggle_requested.connect(lambda: seen.append(True))
    dialog.record_button.click()
    assert seen == [True]
    dialog.set_recording_state(True)
    assert "Stop" in dialog.record_button.text()
    dialog.set_recording_state(False)
    assert "Record" in dialog.record_button.text()


def test_builder_buttons_and_rows_avoid_emoji_and_name_record_state(builder):
    dialog, *_ = builder
    buttons = [
        dialog.add_click_button,
        dialog.add_fixed_button,
        dialog.add_find_button,
        dialog.add_delay_button,
        dialog.add_key_button,
        dialog.add_move_button,
        dialog.add_section_button,
        dialog.add_chord_button,
        dialog.add_image_button,
        dialog.record_button,
    ]
    texts = [b.text() for b in buttons]
    texts += [dialog.step_list.item(i).text() for i in range(dialog.step_list.count())]
    assert not any(any(ord(ch) >= 0x2600 for ch in text) for text in texts), texts
    assert dialog.record_button.text() == "Record"
    assert dialog.record_button.accessibleName() == "Record macro actions"
    assert all(b.toolTip() for b in buttons)
    dialog.set_recording_state(True)
    assert dialog.record_button.text() == "Stop & review"
    assert "Stop" in dialog.record_button.accessibleName()
    dialog.set_recording_state(False)
    assert dialog.record_button.text() == "Record"
    assert dialog.record_button.accessibleName() == "Record macro actions"


def test_inspector_edit_does_not_rebuild_whole_list(qtbot, tmp_path):
    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    steps = [DelayStep(100 + i) for i in range(50)]
    dialog = MacroBuilderDialog(
        steps=steps, runner=runner, store=MacroStore(tmp_path / "m.json"), pick_region=lambda: None
    )
    qtbot.addWidget(dialog)
    dialog.show()
    first_item = dialog.step_list.item(0)
    dialog.step_list.setCurrentRow(25)
    dialog.delay_spin.setValue(999)
    # Untouched rows keep their item objects (no full rebuild), edited row updated.
    assert dialog.step_list.item(0) is first_item
    assert dialog.result_steps()[25] == DelayStep(999)


def test_builder_undo_redo_structural_and_edit(qtbot, tmp_path):
    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    dialog = MacroBuilderDialog(
        steps=[DelayStep(100)],
        runner=runner,
        store=MacroStore(tmp_path / "m.json"),
        pick_region=lambda: None,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.add_click_button.click()
    assert len(dialog.result_steps()) == 2
    dialog.undo_button.click()
    assert dialog.result_steps() == [DelayStep(100)]
    dialog.redo_button.click()
    assert len(dialog.result_steps()) == 2

    dialog.step_list.setCurrentRow(0)
    dialog.delay_spin.setValue(555)
    assert dialog.result_steps()[0] == DelayStep(555)
    dialog.undo_button.click()
    assert dialog.result_steps()[0] == DelayStep(100)


def test_builder_add_section_via_prompt(qtbot, tmp_path, monkeypatch):
    from steadyclick.core.macro import SectionStep
    from steadyclick.ui.macro_builder import MacroBuilderDialog

    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    dialog = MacroBuilderDialog(
        steps=[], runner=runner, store=MacroStore(tmp_path / "m.json"), pick_region=lambda: None
    )
    qtbot.addWidget(dialog)
    dialog.show()
    monkeypatch.setattr(
        "steadyclick.ui.macro_builder.QInputDialog.getText",
        staticmethod(lambda *a, **k: ("Login", True)),
    )
    dialog.add_section_button.click()
    assert dialog.result_steps() == [SectionStep("Login")]

    monkeypatch.setattr(
        "steadyclick.ui.macro_builder.QInputDialog.getText",
        staticmethod(lambda *a, **k: ("", False)),
    )
    dialog.add_section_button.click()
    assert dialog.result_steps() == [SectionStep("Login")]  # cancel adds nothing


def test_builder_section_collapse_and_outline(qtbot, tmp_path):
    from steadyclick.core.macro import ClickStep, DelayStep, SectionStep
    from steadyclick.ui.macro_builder import MacroBuilderDialog

    runner = MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ())))
    steps = [
        SectionStep("Alpha"),
        ClickStep(),
        ClickStep(),
        SectionStep("Beta"),
        DelayStep(100),
    ]
    dialog = MacroBuilderDialog(
        steps=steps, runner=runner, store=MacroStore(tmp_path / "m.json"), pick_region=lambda: None
    )
    qtbot.addWidget(dialog)
    dialog.show()

    # Outline lists both sections; jumping selects the section row.
    outline_texts = [
        dialog.section_outline_combo.itemText(i)
        for i in range(dialog.section_outline_combo.count())
    ]
    assert "Alpha" in outline_texts and "Beta" in outline_texts
    beta_index = outline_texts.index("Beta")
    dialog.section_outline_combo.setCurrentIndex(beta_index)
    assert dialog.step_list.currentRow() == 3

    # Collapse Alpha: its two followers hide, Beta section stays visible.
    dialog.step_list.setCurrentRow(0)
    dialog.section_toggle_button.click()
    assert dialog.step_list.item(1).isHidden() is True
    assert dialog.step_list.item(2).isHidden() is True
    assert dialog.step_list.item(3).isHidden() is False
    dialog.section_toggle_button.click()
    assert dialog.step_list.item(1).isHidden() is False


def test_find_gallery_default_step_is_valid(builder):
    dialog, *_ = builder
    dialog.add_find_button.click()
    step = dialog.result_steps()[-1]
    assert isinstance(step, FindColorStep)
    assert step.palette and step.region[2] >= 1


RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLACK = (0, 0, 0)


def _find_dialog(qtbot, tmp_path, frame, steps=None, pick=(0, 0, 3, 2), store=None):
    mouse = FakeMouse()
    store = store or MacroStore(tmp_path / "macros.json")
    runner = MacroRunner(
        mouse,
        FakeKeyboard(),
        screen=FakeScreen(frame),
        templates_dir=store.path.parent / "templates",
    )
    dialog = MacroBuilderDialog(
        steps=steps
        if steps is not None
        else [FindColorStep(region=(100, 200, 3, 2), palette=(RED,))],
        runner=runner,
        store=store,
        pick_region=lambda: pick,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, runner, mouse


def _red_frame():
    return ScreenFrame(3, 2, (BLACK, GREEN, BLACK, BLACK, BLACK, RED), origin_x=100, origin_y=200)


def test_find_pick_object_fills_palette_and_canvas(qtbot, tmp_path):
    dialog, runner, mouse = _find_dialog(qtbot, tmp_path, _red_frame())
    dialog.find_pick_object_button.click()
    assert dialog._find_frame is not None
    assert RED in dialog._find_palette
    step = dialog.result_steps()[0]
    assert RED in step.palette  # live-applied to the step
    assert mouse.clicks == []


def test_find_canvas_click_adds_pixel_color(qtbot, tmp_path):
    dialog, _runner, _mouse = _find_dialog(qtbot, tmp_path, _red_frame())
    dialog.find_pick_object_button.click()
    dialog._find_palette = [RED]
    dialog._find_palette_dirty = True
    dialog._refresh_find_swatches()
    dialog.find_canvas.pixel_clicked.emit(1, 0)  # the green pixel
    assert GREEN in dialog._find_palette
    assert GREEN in dialog.result_steps()[0].palette


def test_find_pick_scan_sets_spins_and_step(qtbot, tmp_path):
    dialog, _runner, _mouse = _find_dialog(qtbot, tmp_path, _red_frame(), pick=(100, 200, 300, 180))
    dialog.find_pick_scan_button.click()
    assert dialog.find_x_spin.value() == 100
    assert dialog.find_w_spin.value() == 300
    assert dialog.result_steps()[0].region == (100, 200, 300, 180)


def test_find_named_box_apply_and_save(qtbot, tmp_path, monkeypatch):
    store = MacroStore(tmp_path / "macros.json")
    store.save_box("login area", (10, 20, 30, 40))
    dialog, _runner, _mouse = _find_dialog(qtbot, tmp_path, _red_frame(), store=store)
    index = dialog.find_box_combo.findText("login area")
    assert index >= 0
    dialog.find_box_combo.setCurrentIndex(index)
    assert dialog.result_steps()[0].region == (10, 20, 30, 40)

    monkeypatch.setattr(
        "steadyclick.ui.macro_builder.QInputDialog.getText",
        staticmethod(lambda *a, **k: ("corner", True)),
    )
    dialog.find_x_spin.setValue(7)
    dialog.find_save_box_button.click()
    assert store.get_box("corner") == (7, 20, 30, 40)
    assert dialog.find_box_combo.findText("corner") >= 0


def test_find_test_scan_marks_match_without_clicking(qtbot, tmp_path):
    dialog, _runner, mouse = _find_dialog(qtbot, tmp_path, _red_frame())
    dialog.find_pick_object_button.click()
    dialog._find_palette = [RED]
    dialog._find_palette_dirty = True
    dialog._refresh_find_swatches()
    dialog.find_test_scan_button.click()
    assert dialog._find_match == (102, 201)
    assert "102" in dialog.status_label.text()
    assert mouse.clicks == [] and mouse.moves == []


def _image_frame():
    from steadyclick.core.pixels import ScreenFrame

    pixels = [(36, 52, 58)] * (60 * 36)
    for yy in range(10, 26):
        for xx in range(18, 42):
            pixels[yy * 60 + xx] = (220, 30, 40)
    return ScreenFrame(60, 36, tuple(pixels), origin_x=400, origin_y=300)


def test_image_mode_requires_picked_image_first(qtbot, tmp_path):
    dialog, _runner, _mouse = _find_dialog(qtbot, tmp_path, _image_frame())
    dialog.find_mode_combo.setCurrentIndex(dialog.find_mode_combo.findData("image"))
    # No template picked yet: stays a color step, combo reverts, status explains.
    assert isinstance(dialog.result_steps()[0], FindColorStep)
    assert dialog.find_mode_combo.currentData() == "color"
    assert "image" in dialog.status_label.text().lower()


def test_image_pick_converts_step_and_test_scan_marks_match(qtbot, tmp_path):
    from steadyclick.core.macro import ImageMatchStep

    dialog, _runner, mouse = _find_dialog(qtbot, tmp_path, _image_frame(), pick=(418, 310, 24, 16))
    dialog.find_mode_combo.setCurrentIndex(dialog.find_mode_combo.findData("image"))
    dialog.find_pick_image_button.click()

    step = dialog.result_steps()[0]
    assert isinstance(step, ImageMatchStep)
    template_path = dialog._store.path.parent / "templates" / step.template
    assert template_path.exists()

    dialog.find_x_spin.setValue(400)
    dialog.find_y_spin.setValue(300)
    dialog.find_w_spin.setValue(60)
    dialog.find_h_spin.setValue(36)
    dialog.find_threshold_spin.setValue(99)
    dialog.find_test_scan_button.click()
    assert "Match" in dialog.status_label.text()
    assert dialog._find_match == (430, 318)  # center-ish match point (global)
    assert mouse.clicks == []


def test_image_selection_loads_controls(qtbot, tmp_path):
    from steadyclick.core.macro import ImageMatchStep

    step = ImageMatchStep(
        region=(10, 20, 30, 40),
        template="template-x.png",
        threshold=0.8,
        click_at="top_left",
        on_not_found="stop",
    )
    dialog, _runner, _mouse = _find_dialog(qtbot, tmp_path, _image_frame(), steps=[step])
    _select(dialog, 0)
    assert dialog.find_mode_combo.currentData() == "image"
    assert dialog.find_threshold_spin.value() == 80
    assert dialog.find_click_at_combo.currentData() == "top_left"
    assert "template-x.png" in dialog.find_template_label.text()


def test_image_scale_and_grayscale_controls_round_trip(qtbot, tmp_path):
    from steadyclick.core.macro import ImageMatchStep

    step = ImageMatchStep(
        region=(10, 20, 30, 40),
        template="template-x.png",
        threshold=0.85,
        click_at="center",
        scale_mode="multi",
        grayscale=True,
    )
    dialog, _runner, _mouse = _find_dialog(qtbot, tmp_path, _image_frame(), steps=[step])
    _select(dialog, 0)
    assert dialog.find_scale_combo.currentData() == "multi"
    assert dialog.find_grayscale_check.isChecked() is True

    dialog.find_scale_combo.setCurrentIndex(dialog.find_scale_combo.findData("single"))
    dialog.find_grayscale_check.setChecked(False)
    updated = dialog.result_steps()[0]
    assert updated.scale_mode == "single"
    assert updated.grayscale is False
    assert updated.template == "template-x.png"


def test_find_selection_loads_controls(qtbot, tmp_path):
    step = FindColorStep(region=(50, 60, 70, 80), palette=(RED,), tolerance=9, on_not_found="stop")
    dialog, _runner, _mouse = _find_dialog(qtbot, tmp_path, _red_frame(), steps=[step])
    _select(dialog, 0)
    assert dialog.find_x_spin.value() == 50
    assert dialog.find_w_spin.value() == 70
    assert dialog.find_tolerance_spin.value() == 9
    assert dialog.find_not_found_combo.currentData() == "stop"


def test_builder_empty_steps_shows_guidance_hint(qtbot, tmp_path):
    from PySide6.QtWidgets import QLabel

    store = MacroStore(tmp_path / "macros.json")
    dialog = MacroBuilderDialog(
        steps=[],
        runner=MacroRunner(FakeMouse(), FakeKeyboard(), screen=FakeScreen(ScreenFrame(0, 0, ()))),
        store=store,
        pick_region=lambda: None,
    )
    qtbot.addWidget(dialog)
    hints = [w for w in dialog.findChildren(QLabel) if w.objectName() == "builderEmptyHint"]
    assert hints, "expected builderEmptyHint label"
    assert "No steps yet" in hints[0].text()


def test_builder_add_step_group_promotes_chord_and_find_image(builder):
    dialog, *_ = builder
    assert dialog.add_chord_button.accessibleName() == "Add chord step"
    assert dialog.add_image_button.accessibleName() == "Add image search step"


def test_builder_template_buttons_have_plain_language_names(builder):
    dialog, *_ = builder
    tooltips = {
        dialog.template_click3_button: "Insert 3 click steps",
        dialog.template_wait_find_button: "Wait then find a color and click it",
        dialog.template_repeat_fixed_button: "Repeat a fixed click 10 times",
        dialog.template_find_image_button: "Insert an image search step",
    }
    for button, phrase in tooltips.items():
        tooltip = button.toolTip() or ""
        assert phrase in tooltip, f"{button.objectName()} tooltip missing '{phrase}': {tooltip!r}"


def test_find_advanced_options_in_collapsible_section(qtbot, tmp_path):
    from PySide6.QtWidgets import QWidget

    dialog, *_ = _find_dialog(qtbot, tmp_path, _red_frame())
    collapsibles = [
        w for w in dialog.findChildren(QWidget) if w.objectName() == "collapsibleSection"
    ]
    assert collapsibles, "expected a collapsibleSection on the find page"
    assert any(dialog.find_threshold_spin in c.findChildren(QWidget) for c in collapsibles)


def test_find_page_shows_guided_capture_hint(qtbot, tmp_path):
    from PySide6.QtWidgets import QLabel

    dialog, *_ = _find_dialog(qtbot, tmp_path, _red_frame())
    labels = [w for w in dialog.findChildren(QLabel) if w.objectName() == "findGuidedHint"]
    assert labels
    assert "Guided capture" in labels[0].text()


def test_selected_step_summary_updates(builder):
    from PySide6.QtWidgets import QLabel

    dialog, *_ = builder
    _select(dialog, 1)
    summary = [w for w in dialog.findChildren(QLabel) if w.objectName() == "builderStepSummary"]
    assert summary
    assert "Wait 250 ms" in summary[0].text()


def test_move_and_fixed_field_labels(builder):
    from PySide6.QtWidgets import QLabel

    labels = {w.objectName(): w for w in builder[0].findChildren(QLabel)}
    assert "moveFieldHint" in labels
    assert "X" in labels["moveFieldHint"].text()
    assert "Y" in labels["moveFieldHint"].text()
    assert "fixedFieldHint" in labels
    assert "X" in labels["fixedFieldHint"].text()
    assert "Y" in labels["fixedFieldHint"].text()


def test_selected_step_shows_position_and_details(builder):
    from PySide6.QtWidgets import QLabel

    dialog, *_ = builder
    _select(dialog, 0)
    pos = [w for w in dialog.findChildren(QLabel) if w.objectName() == "builderStepPosition"]
    assert pos
    assert pos[0].text() == "Step 1 of 2"
    summary = [w for w in dialog.findChildren(QLabel) if w.objectName() == "builderStepSummary"]
    assert summary
    assert "Click" in summary[0].text()
    assert dialog.duplicate_button.isEnabled()
    assert dialog.delete_button.isEnabled()

    _select(dialog, 1)
    assert pos[0].text() == "Step 2 of 2"
    assert "Wait 250 ms" in summary[0].text()


def test_no_selection_shows_clear_edit_state(qtbot, tmp_path):
    from PySide6.QtWidgets import QLabel

    dialog = MacroBuilderDialog(
        steps=[],
        runner=MacroRunner(FakeMouse(), FakeKeyboard()),
        store=MacroStore(tmp_path / "macros.json"),
    )
    qtbot.addWidget(dialog)
    dialog.show()
    pos = [w for w in dialog.findChildren(QLabel) if w.objectName() == "builderStepPosition"]
    assert pos
    assert pos[0].text() == "No step selected"
    summary = [w for w in dialog.findChildren(QLabel) if w.objectName() == "builderStepSummary"]
    assert summary
    assert "Select a step" in summary[0].text()
    assert not dialog.duplicate_button.isEnabled()
    assert not dialog.delete_button.isEnabled()
    dialog.close()
