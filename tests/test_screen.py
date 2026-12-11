import pytest
from PySide6.QtGui import QImage

from fakes import FakeScreen
from steadyclick.core.pixels import ScreenFrame
from steadyclick.core.screen import (
    clamp_region_to_screen,
    logical_region_to_physical,
    pixels_from_qimage,
)


def test_clamp_inside():
    assert clamp_region_to_screen((10, 10, 100, 50), (0, 0, 1920, 1080)) == (10, 10, 100, 50)


def test_clamp_partial_overlap_shrinks():
    assert clamp_region_to_screen((-20, 1000, 100, 200), (0, 0, 1920, 1080)) == (0, 1000, 80, 80)


def test_clamp_outside_is_none():
    assert clamp_region_to_screen((5000, 0, 100, 100), (0, 0, 1920, 1080)) is None
    assert clamp_region_to_screen((0, 0, 0, 10), (0, 0, 1920, 1080)) is None


def test_clamp_second_monitor_negative_origin():
    screen = (-1920, 0, 1920, 1080)
    assert clamp_region_to_screen((-100, 10, 50, 50), screen) == (-100, 10, 50, 50)
    assert clamp_region_to_screen((-1950, 10, 100, 50), screen) == (-1920, 10, 70, 50)


def test_pixels_from_qimage_with_stride_padding():
    image = QImage(3, 2, QImage.Format.Format_RGB888)
    rows = [
        [(255, 0, 0), (0, 255, 0), (0, 0, 255)],
        [(1, 2, 3), (4, 5, 6), (7, 8, 9)],
    ]
    stride = image.bytesPerLine()
    view = image.bits()
    raw = bytearray(bytes(view))
    for y, row in enumerate(rows):
        for x, (r, g, b) in enumerate(row):
            off = y * stride + x * 3
            raw[off], raw[off + 1], raw[off + 2] = r, g, b
    view[:] = bytes(raw)

    pixels = pixels_from_qimage(image)
    assert pixels == tuple(px for row in rows for px in row)


def test_fake_screen_records_and_returns():
    frame = ScreenFrame(1, 1, ((9, 9, 9),), origin_x=5, origin_y=6)
    screen = FakeScreen(frame)
    got = screen.capture((5, 6, 1, 1))
    assert got is frame
    assert screen.regions == [(5, 6, 1, 1)]


def test_logical_region_to_physical_single_screen():
    # Primary screen at logical origin, DPR 1.25, virtual origin (0,0).
    physical = logical_region_to_physical((708, 368, 60, 60), (0, 0, 1536, 864), (0, 0), 1.25)
    assert physical == (885, 460, 75, 75)


def test_logical_region_to_physical_second_monitor():
    # Second monitor logical origin (-1920, 0); virtual physical origin
    # (-1920, 0) at DPR 1.0 for simplicity.
    physical = logical_region_to_physical(
        (-100, 10, 50, 50), (-1920, 0, 1920, 1080), (-1920, 0), 1.0
    )
    assert physical == (-100, 10, 50, 50)


def test_frame_pixel_scale_default_and_validation():
    f = ScreenFrame(1, 1, ((0, 0, 0),))
    assert f.pixel_scale == 1.0
    with pytest.raises(ValueError):
        ScreenFrame(1, 1, ((0, 0, 0),), pixel_scale=0)
