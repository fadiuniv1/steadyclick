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


def _pattern_template(w=24, h=16):
    pixels = [RED] * (w * h)
    for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        pixels[cy * w + cx] = WHITE
    pixels[(h // 2) * w + (w // 2)] = BLACK
    return ScreenFrame(w, h, tuple(pixels))


def _frame_with_scaled_pattern(scaled_w, scaled_h, at):
    from steadyclick.core.imaging import _resample

    scaled = _resample(_pattern_template(), scaled_w, scaled_h)
    pixels = [BLACK] * (60 * 36)
    ox, oy = at
    for y in range(scaled_h):
        for x in range(scaled_w):
            pixels[(oy + y) * 60 + (ox + x)] = scaled.pixels[y * scaled_w + x]
    return ScreenFrame(60, 36, tuple(pixels))


def test_multi_scale_finds_enlarged_template():
    frame = _frame_with_scaled_pattern(36, 24, (10, 8))
    match = best_template_match(frame, _pattern_template(), scales=(0.75, 1.0, 1.5))
    assert match is not None
    assert (match.x, match.y, match.width, match.height) == (10, 8, 36, 24)
    assert match.scale == 1.5
    assert match.score == 1.0


def test_multi_scale_finds_shrunk_template():
    frame = _frame_with_scaled_pattern(18, 12, (20, 10))
    match = best_template_match(frame, _pattern_template(), scales=(0.75, 1.0, 1.5))
    assert match is not None
    assert (match.x, match.y, match.width, match.height) == (20, 10, 18, 12)
    assert match.scale == 0.75


def test_single_scale_does_not_match_enlarged_template():
    frame = _frame_with_scaled_pattern(36, 24, (10, 8))
    match = best_template_match(frame, _pattern_template())  # default single scale
    assert match is None or match.score < 1.0


def test_grayscale_matches_luminance_twins_better():
    frame = frame_with_rect(color=(100, 150, 200))
    template = ScreenFrame(12, 9, tuple([(120, 120, 120)] * (12 * 9)))
    color_match = best_template_match(frame, template)
    gray_match = best_template_match(frame, template, grayscale=True)
    assert color_match is not None and gray_match is not None
    assert gray_match.score > color_match.score
    assert gray_match.score > 0.9
    assert (gray_match.x, gray_match.y) == (10, 8)


def test_mask_color_ignores_template_background():
    from steadyclick.core.imaging import find_all_matches

    # Template: black border (mask) with a red 2x2 center.
    tpix = [BLACK] * (6 * 4)
    for yy in (1, 2):
        for xx in (2, 3):
            tpix[yy * 6 + xx] = RED
    template = ScreenFrame(6, 4, tuple(tpix))
    # Frame: white background with the red center at (20, 10) — the black
    # template border would never match, so masking is required for a hit.
    pixels = [WHITE] * (40 * 30)
    for yy in range(10, 12):
        for xx in range(20, 22):
            pixels[yy * 40 + xx] = RED
    frame = ScreenFrame(40, 30, tuple(pixels))

    unmasked = best_template_match(frame, template)
    assert unmasked is None or unmasked.score < 0.99
    masked = best_template_match(frame, template, mask_color=BLACK)
    assert masked is not None
    assert masked.score == 1.0
    # Match top-left such that its red center aligns at (20,10): x=18, y=9.
    assert (masked.x, masked.y) == (18, 9)

    finds = find_all_matches(frame, template, threshold=0.99, mask_color=BLACK)
    assert len(finds) == 1 and finds[0].x == 18


def test_find_all_matches_nonmax_suppression():
    from steadyclick.core.imaging import find_all_matches

    frame = frame_with_rect(width=60, height=36, rect=(10, 8, 12, 9))
    finds = find_all_matches(frame, template_rect(12, 9), threshold=0.99)
    # Overlapping near-perfect positions collapse to the single best box.
    assert len(finds) == 1
    assert (finds[0].x, finds[0].y) == (10, 8)


def test_near_match_scores_between():
    frame = frame_with_rect(color=(200, 40, 50))  # close to RED but not exact
    match = best_template_match(frame, template_rect())
    assert match is not None
    assert 0.8 < match.score < 1.0
    assert (match.x, match.y) == (10, 8)
