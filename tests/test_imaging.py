from steadyclick.core.imaging import best_template_match
from steadyclick.core.pixels import ScreenFrame

BLACK = (0, 0, 0)
RED = (220, 30, 40)
WHITE = (255, 255, 255)


def frame_with_rect(width=40, height=30, rect=(10, 8, 12, 9), color=RED, bg=BLACK, origin=(0, 0)):
    pixels = [bg] * (width * height)
    rx, ry, rw, rh = rect
    for y in range(ry, ry + rh):
        for x in range(rx, rx + rw):
            pixels[y * width + x] = color
    return ScreenFrame(width, height, tuple(pixels), origin_x=origin[0], origin_y=origin[1])


def template_rect(w=12, h=9, color=RED):
    return ScreenFrame(w, h, tuple([color] * (w * h)))


def test_exact_match_location_and_perfect_score():
    frame = frame_with_rect()
    match = best_template_match(frame, template_rect())
    assert match is not None
    assert (match.x, match.y) == (10, 8)
    assert (match.width, match.height) == (12, 9)
    assert match.score == 1.0


def test_no_match_still_returns_best_below_threshold():
    frame = frame_with_rect(color=WHITE)
    match = best_template_match(frame, template_rect())
    assert match is not None
    assert match.score < 0.9


def test_template_larger_than_frame_returns_none():
    frame = frame_with_rect(width=10, height=10, rect=(0, 0, 2, 2))
    assert best_template_match(frame, template_rect(12, 9)) is None


def test_empty_inputs_return_none():
    assert best_template_match(ScreenFrame(0, 0, ()), template_rect()) is None
    assert best_template_match(frame_with_rect(), ScreenFrame(0, 0, ())) is None


def test_downscaled_search_maps_back_to_original_coordinates():
    # Large frame forces the working-size stride; the match must map back.
    frame = frame_with_rect(width=400, height=300, rect=(200, 120, 40, 30))
    template = template_rect(40, 30)
    match = best_template_match(frame, template)
    assert match is not None
    assert (match.x, match.y) == (200, 120)
    assert match.score == 1.0


def test_near_match_scores_between():
    frame = frame_with_rect(color=(200, 40, 50))  # close to RED but not exact
    match = best_template_match(frame, template_rect())
    assert match is not None
    assert 0.8 < match.score < 1.0
    assert (match.x, match.y) == (10, 8)
