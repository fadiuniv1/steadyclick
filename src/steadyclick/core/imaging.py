"""Template (image) matching over ScreenFrame pixels. Pure stdlib.

Searches are performed on a downscaled working copy (stride sampled) so
pure-Python scoring stays fast; returned coordinates map back to the
original frame's device pixels. Similarity is 1 - mean_absolute_RGB_error
/ 255, i.e. 1.0 for an exact match. Multi-scale search tries the template
at several scales (closest to 1.0 first, ties keep the earlier scale);
grayscale mode compares luminance only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from steadyclick.core.pixels import ScreenFrame

MAX_WORKING_SIZE = 200
MULTI_SCALES = (0.75, 1.0, 1.5)


@dataclass(frozen=True, slots=True)
class MatchResult:
    score: float
    x: int
    y: int
    width: int
    height: int
    scale: float = 1.0


def _sample(frame: ScreenFrame, stride: int) -> ScreenFrame:
    if stride <= 1:
        return frame
    width = math.ceil(frame.width / stride)
    height = math.ceil(frame.height / stride)
    pixels = tuple(
        frame.pixels[(y * stride) * frame.width + (x * stride)]
        for y in range(height)
        for x in range(width)
    )
    return ScreenFrame(
        width,
        height,
        pixels,
        origin_x=frame.origin_x,
        origin_y=frame.origin_y,
        pixel_scale=frame.pixel_scale,
    )


def _resample(frame: ScreenFrame, new_width: int, new_height: int) -> ScreenFrame:
    """Nearest-neighbor resize to an explicit size."""
    pixels = []
    for y in range(new_height):
        src_y = min(frame.height - 1, int(y * frame.height / new_height))
        for x in range(new_width):
            src_x = min(frame.width - 1, int(x * frame.width / new_width))
            pixels.append(frame.pixels[src_y * frame.width + src_x])
    return ScreenFrame(
        new_width,
        new_height,
        tuple(pixels),
        origin_x=frame.origin_x,
        origin_y=frame.origin_y,
        pixel_scale=frame.pixel_scale,
    )


def _grayscale(frame: ScreenFrame) -> ScreenFrame:
    pixels = tuple(
        (lum := round(0.299 * r + 0.587 * g + 0.114 * b), lum, lum) for r, g, b in frame.pixels
    )
    return ScreenFrame(
        frame.width,
        frame.height,
        pixels,
        origin_x=frame.origin_x,
        origin_y=frame.origin_y,
        pixel_scale=frame.pixel_scale,
    )


def normalize_mask_color(mask_color: object) -> tuple | None:
    """Validate an optional mask color (a 3-item sequence)."""
    if mask_color is None:
        return None
    if isinstance(mask_color, tuple):
        if len(mask_color) != 3:
            raise ValueError(f"mask_color must be a 3-item sequence, got {mask_color!r}.")
        return mask_color
    try:
        items = tuple(mask_color)
    except TypeError:
        raise ValueError(f"mask_color must be a 3-item sequence, got {mask_color!r}.") from None
    if len(items) != 3:
        raise ValueError(f"mask_color must be a 3-item sequence, got {mask_color!r}.")
    return items


def _best_at(
    small_frame: ScreenFrame, small_template: ScreenFrame, mask_color: tuple | None = None
) -> tuple[float, int, int] | None:
    """Best (score, x, y) of an already-sampled template inside a sampled frame.

    Template pixels equal to `mask_color` are ignored: they impose no
    constraint on the frame and are excluded from both the error sum
    and the total.
    """
    fw, fh = small_frame.width, small_frame.height
    tw, th = small_template.width, small_template.height
    if tw > fw or th > fh:
        return None
    fp, tp = small_frame.pixels, small_template.pixels
    compared = 0
    for b in tp:
        if mask_color is None or b != mask_color:
            compared += 1
    if compared == 0:
        return (1.0, 0, 0)
    total = compared * 3
    best_score = -1.0
    best_x = 0
    best_y = 0
    best_error: int | None = None
    for top in range(fh - th + 1):
        for left in range(fw - tw + 1):
            error = 0
            idx = 0
            pruned = False
            for row in range(th):
                base = (top + row) * fw + left
                for col in range(tw):
                    b = tp[idx]
                    idx += 1
                    if mask_color is not None and b == mask_color:
                        continue
                    a = fp[base + col]
                    error += abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])
                    if best_error is not None and error >= best_error:
                        pruned = True
                        break
                if pruned:
                    break
            if pruned:
                continue
            if best_error is None or error < best_error:
                best_error = error
                best_x = left
                best_y = top
                best_score = 1.0 - (error / total) / 255.0
                if best_error == 0:
                    return (1.0, best_x, best_y)
    if best_error is None:
        return None
    return (best_score, best_x, best_y)


def best_template_match(
    frame: ScreenFrame,
    template: ScreenFrame,
    max_working_size: int = MAX_WORKING_SIZE,
    scales: tuple[float, ...] = (1.0,),
    grayscale: bool = False,
    mask_color: tuple | None = None,
) -> MatchResult | None:
    """Best-scoring position of `template` inside `frame`, or None if it cannot fit.

    Tries each scale in `scales` (ordered closest-to-1.0 first); the
    returned match carries the winning scale and the scaled template size
    in original frame device pixels. `mask_color` names template pixels
    that are ignored (no constraint on the frame).
    """
    mask_color = normalize_mask_color(mask_color)
    if frame.is_empty() or template.is_empty():
        return None
    if grayscale:
        frame = _grayscale(frame)
        template = _grayscale(template)
    stride = max(1, math.ceil(max(frame.width, frame.height) / max_working_size))
    small_frame = _sample(frame, stride)
    ordered = sorted((s for s in scales if s > 0), key=lambda s: abs(s - 1.0))
    best: MatchResult | None = None
    for scale in ordered:
        scaled_w = max(1, round(template.width * scale))
        scaled_h = max(1, round(template.height * scale))
        if scaled_w > frame.width or scaled_h > frame.height:
            continue
        resized = template if scale == 1.0 else _resample(template, scaled_w, scaled_h)
        small_template = _sample(resized, stride)
        found = _best_at(small_frame, small_template, mask_color=mask_color)
        if found is None:
            continue
        score, small_x, small_y = found
        if best is None or score > best.score:
            best = MatchResult(score, small_x * stride, small_y * stride, scaled_w, scaled_h, scale)
            if best.score >= 1.0:
                break
    return best


def _score_at(
    frame: ScreenFrame,
    template: ScreenFrame,
    left: int,
    top: int,
    mask_color: tuple | None = None,
) -> float:
    """Score of `template` placed with its top-left at (left, top)."""
    total = 0
    error = 0
    compared = 0
    idx = 0
    for row in range(template.height):
        for col in range(template.width):
            b = template.pixels[idx]
            idx += 1
            if mask_color is not None and b == mask_color:
                continue
            a = frame.pixels[(top + row) * frame.width + (left + col)]
            error += abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])
            compared += 1
    total = compared * 3
    if total == 0:
        return 1.0
    return 1.0 - (error / total) / 255.0


def _boxes_overlap(x: int, y: int, w: int, h: int, other: MatchResult) -> bool:
    return not (
        x + w <= other.x
        or x >= other.x + other.width
        or y + h <= other.y
        or y >= other.y + other.height
    )


def find_all_matches(
    frame: ScreenFrame,
    template: ScreenFrame,
    threshold: float = 0.99,
    mask_color: tuple | None = None,
) -> list[MatchResult]:
    """All template placements whose score is at least `threshold`.

    Masked template pixels (equal to `mask_color`) are ignored, so a
    background-heavy template can match on its content alone.
    Non-maximum suppression: overlapping candidates are dropped in
    favor of the higher-scoring one (ties keep the earlier top-left).
    """
    threshold = float(threshold)
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"threshold must be in [0, 1], got {threshold!r}.")
    mask_color = normalize_mask_color(mask_color)
    if frame.is_empty() or template.is_empty():
        return []
    tw, th = template.width, template.height
    fw, fh = frame.width, frame.height
    if tw > fw or th > fh:
        return []
    candidates: list[tuple[float, int, int]] = []
    for top in range(fh - th + 1):
        for left in range(fw - tw + 1):
            score = _score_at(frame, template, left, top, mask_color)
            if score >= threshold:
                candidates.append((score, left, top))
    candidates.sort(key=lambda c: (-c[0], c[2], c[1]))
    matches: list[MatchResult] = []
    for score, left, top in candidates:
        if any(_boxes_overlap(left, top, tw, th, m) for m in matches):
            continue
        matches.append(MatchResult(score, left, top, tw, th, 1.0))
    return matches
