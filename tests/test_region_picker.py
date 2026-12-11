from steadyclick.ui.region_picker import RegionPickerDialog, normalize_rect


def test_normalize_rect_all_quadrants():
    assert normalize_rect((10, 10), (30, 40)) == (10, 10, 20, 30)
    assert normalize_rect((30, 40), (10, 10)) == (10, 10, 20, 30)
    assert normalize_rect((30, 10), (10, 40)) == (10, 10, 20, 30)
    assert normalize_rect((10, 40), (30, 10)) == (10, 10, 20, 30)


def test_normalize_rect_degenerate_point_is_1x1():
    assert normalize_rect((5, 5), (5, 5)) == (5, 5, 1, 1)


def test_picker_starts_without_selection(qtbot):
    dialog = RegionPickerDialog()
    qtbot.addWidget(dialog)
    assert dialog.result_region() is None
    assert dialog.has_selection() is False


def test_picker_result_after_drag_points(qtbot):
    dialog = RegionPickerDialog()
    qtbot.addWidget(dialog)
    dialog._start = (10, 20)
    dialog._current = (60, 80)
    region = dialog.result_region()
    assert region is not None
    _x, _y, w, h = region
    assert (w, h) == (50, 60)
    assert dialog.has_selection() is True
