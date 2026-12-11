import pytest

from steadyclick.core.pixels import (
    ScreenFrame,
    clamp_rgb,
    clamp_tolerance,
    extract_palette,
    find_matching_pixel,
)

RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
BLACK = (0, 0, 0)


def frame(rows, origin=(0, 0)):
    height = len(rows)
    width = len(rows[0]) if rows else 0
    pixels = tuple(px for row in rows for px in row)
    return ScreenFrame(width, height, pixels, origin_x=origin[0], origin_y=origin[1])


def test_frame_validation():
    with pytest.raises(ValueError):
        ScreenFrame(2, 2, (RED,))  # too few pixels
    with pytest.raises(ValueError):
        ScreenFrame(-1, 2, ())
    empty = ScreenFrame(0, 0, ())
    assert empty.pixels == ()


def test_find_first_match_in_reading_order():
    f = frame([[BLACK, BLUE, RED], [GREEN, RED, BLACK]])
    assert find_matching_pixel(f, (RED,)) == (2, 0)
    assert find_matching_pixel(f, (RED, GREEN)) == (2, 0)  # red at row0 wins over green row1
    assert find_matching_pixel(f, (GREEN,)) == (0, 1)


def test_find_no_match_and_empty_inputs():
    f = frame([[BLACK, BLACK]])
    assert find_matching_pixel(f, (RED,)) is None
    assert find_matching_pixel(f, ()) is None
    assert find_matching_pixel(frame([]), (RED,)) is None


def test_tolerance_per_channel():
    f = frame([[(250, 10, 3)]])
    assert find_matching_pixel(f, (RED,), tolerance=0) is None
    assert find_matching_pixel(f, (RED,), tolerance=9) is None  # green diff is 10
    assert find_matching_pixel(f, (RED,), tolerance=10) == (0, 0)
    assert find_matching_pixel(f, ((250, 10, 3),), tolerance=0) == (0, 0)


def test_clamps():
    assert clamp_tolerance(-5) == 0
    assert clamp_tolerance(9999) == 64
    assert clamp_tolerance("lots") == 0  # type: ignore[arg-type]
    assert clamp_rgb((300, -2, 12)) == (255, 0, 12)
    assert clamp_rgb((1, 2)) == (0, 0, 0)


def test_extract_palette_frequency_and_cap():
    rows = [
        [RED, RED, BLUE, BLACK],
        [RED, BLUE, BLACK, GREEN],
        [BLACK, BLACK, BLACK, BLACK],
    ]
    palette = extract_palette(frame(rows), max_colors=2)
    assert len(palette) == 2
    assert palette[0] == BLACK  # most frequent first
    assert RED in palette or BLUE in palette


def test_extract_palette_dedupes_near_colors():
    near_red = (250, 4, 2)
    rows = [[RED, near_red, RED, near_red, RED, near_red]]
    palette = extract_palette(frame(rows), max_colors=64)
    assert palette == (RED,)  # near-duplicate suppressed


def test_extract_palette_empty_frame():
    assert extract_palette(frame([])) == ()
    assert extract_palette(frame([[BLACK]]), max_colors=0) == ()
