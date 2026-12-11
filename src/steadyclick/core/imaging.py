"""Template (image) matching over ScreenFrame pixels. Pure stdlib.

Searches are performed on a downscaled working copy (stride sampled) so
pure-Python scoring stays fast; returned coordinates map back to the
original frame's device pixels. Similarity is 1 - mean_absolute_RGB_error
/ 255, i.e. 1.0 for an exact match.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from steadyclick.core.pixels import ScreenFrame

MAX_WORKING_SIZE = 200


@dataclass(frozen=True, slots=True)
class MatchResult:
    score: float
    x: int
    y: int
    width: int
    height: int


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


def best_template_match(
    frame: ScreenFrame,
    template: ScreenFrame,
    max_working_size: int = MAX_WORKING_SIZE,
) -> MatchResult | None:
    """Best-scoring position of `template` inside `frame`, or None if it cannot fit."""
    if frame.is_empty() or template.is_empty():
        return None
    if template.width > frame.width or template.height > frame.height:
        return None
    stride = max(1, math.ceil(max(frame.width, frame.height) / max_working_size))
    small_frame = _sample(frame, stride)
    small_template = _sample(template, stride)
    if small_template.width > small_frame.width or small_template.height > small_frame.height:
        return None

    fw, fh = small_frame.width, small_frame.height
    tw, th = small_template.width, small_template.height
    fp, tp = small_frame.pixels, small_template.pixels
    template_pixels_total = tw * th * 3

    best_score = -1.0
    best_x = 0
    best_y = 0
    # Track the best total absolute error; prune candidates early once the
    # running error can no longer beat it.
    best_error: int | None = None
    for top in range(fh - th + 1):
        for left in range(fw - tw + 1):
            error = 0
            idx = 0
            pruned = False
            for row in range(th):
                base = (top + row) * fw + left
                for col in range(tw):
                    a = fp[base + col]
                    b = tp[idx]
                    idx += 1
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
                best_score = 1.0 - (error / template_pixels_total) / 255.0
                if best_error == 0:
                    return MatchResult(
                        1.0, best_x * stride, best_y * stride, template.width, template.height
                    )
    if best_error is None:
        return None
    return MatchResult(
        best_score, best_x * stride, best_y * stride, template.width, template.height
    )
