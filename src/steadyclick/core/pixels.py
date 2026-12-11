"""Pure pixel matching: frames, first-match search, palette extraction.

No Qt, no screen access, no I/O — everything here operates on synthetic
pixel tuples so it can be tested exhaustively without a display.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

RGB = tuple[int, int, int]

MAX_TOLERANCE = 64
MAX_PALETTE_COLORS = 64
# Two colors closer than this (max per-channel difference) are treated as
# the same palette entry when extracting from a capture.
_NEAR_DUPLICATE_DISTANCE = 10


def clamp_tolerance(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, min(MAX_TOLERANCE, int(value)))


def clamp_rgb(value: object) -> RGB:
    try:
        r, g, b = value  # type: ignore[union-attr]
    except Exception:
        return (0, 0, 0)
    channels = []
    for channel in (r, g, b):
        if isinstance(channel, bool) or not isinstance(channel, (int, float)):
            channels.append(0)
        else:
            channels.append(max(0, min(255, int(channel))))
    return (channels[0], channels[1], channels[2])


@dataclass(frozen=True, slots=True)
class ScreenFrame:
    """A rectangular block of pixels in row-major order."""

    width: int
    height: int
    pixels: tuple[RGB, ...]
    origin_x: int = 0
    origin_y: int = 0
    # Device pixels per logical pixel (display scaling / devicePixelRatio).
    pixel_scale: float = 1.0

    def __post_init__(self) -> None:
        if self.width < 0 or self.height < 0:
            raise ValueError("Frame dimensions must not be negative.")
        if not isinstance(self.pixel_scale, (int, float)) or self.pixel_scale <= 0:
            raise ValueError("pixel_scale must be positive.")
        object.__setattr__(self, "pixels", tuple(clamp_rgb(p) for p in self.pixels))
        expected = self.width * self.height
        if len(self.pixels) != expected:
            raise ValueError(
                f"Frame is {self.width}x{self.height} but has {len(self.pixels)} pixels."
            )

    def pixel_at(self, x: int, y: int) -> RGB:
        return self.pixels[y * self.width + x]

    def is_empty(self) -> bool:
        return self.width == 0 or self.height == 0


def _matches(pixel: RGB, target: RGB, tolerance: int) -> bool:
    return (
        abs(pixel[0] - target[0]) <= tolerance
        and abs(pixel[1] - target[1]) <= tolerance
        and abs(pixel[2] - target[2]) <= tolerance
    )


def find_matching_pixel(
    frame: ScreenFrame,
    palette: tuple[RGB, ...],
    tolerance: int = 0,
) -> tuple[int, int] | None:
    """First frame-local pixel matching any palette color (reading order)."""
    if frame.is_empty() or not palette:
        return None
    tolerance = clamp_tolerance(tolerance)
    targets = [clamp_rgb(c) for c in palette]
    for index, pixel in enumerate(frame.pixels):
        for target in targets:
            if _matches(pixel, target, tolerance):
                return (index % frame.width, index // frame.width)
    return None


def extract_palette(frame: ScreenFrame, max_colors: int = MAX_PALETTE_COLORS) -> tuple[RGB, ...]:
    """Most frequent colors first, near-duplicates suppressed, capped."""
    if frame.is_empty() or max_colors <= 0:
        return ()
    counts = Counter(frame.pixels)
    palette: list[RGB] = []
    for color, _count in counts.most_common():
        if any(
            max(abs(color[0] - kept[0]), abs(color[1] - kept[1]), abs(color[2] - kept[2]))
            <= _NEAR_DUPLICATE_DISTANCE
            for kept in palette
        ):
            continue
        palette.append(color)
        if len(palette) >= max_colors:
            break
    return tuple(palette)
