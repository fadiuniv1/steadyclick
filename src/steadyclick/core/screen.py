"""Screen capture behind a small protocol (Qt in production, fakes in tests).

Regions are global logical coordinates `(x, y, width, height)`. Captured
frames carry their logical origin plus `pixel_scale` (device pixels per
logical pixel) so callers can map a match back to mouse coordinates on
scaled displays.
"""

from __future__ import annotations

import sys
from typing import Protocol

from steadyclick.core.pixels import RGB, ScreenFrame

Region = tuple[int, int, int, int]


class ScreenCapture(Protocol):
    def capture(self, region: Region) -> ScreenFrame: ...


def clamp_region_to_screen(region: Region, screen_rect: Region) -> Region | None:
    """Intersect a region with a screen rect; None when there is no overlap."""
    x, y, w, h = (int(v) for v in region)
    sx, sy, sw, sh = (int(v) for v in screen_rect)
    if w <= 0 or h <= 0 or sw <= 0 or sh <= 0:
        return None
    left = max(x, sx)
    top = max(y, sy)
    right = min(x + w, sx + sw)
    bottom = min(y + h, sy + sh)
    if right <= left or bottom <= top:
        return None
    return (left, top, right - left, bottom - top)


def load_image_frame(path) -> ScreenFrame:
    """Load a template PNG/JPG from disk into a ScreenFrame (origin 0,0)."""
    from PySide6.QtGui import QImage

    image = QImage(str(path))
    if image.isNull():
        raise RuntimeError(f"Could not load template image: {path}")
    pixels = pixels_from_qimage(image)
    return ScreenFrame(image.width(), image.height(), pixels)


def pixels_from_qimage(image) -> tuple[RGB, ...]:
    """Convert a QImage to row-major RGB tuples, honoring bytesPerLine padding."""
    from PySide6.QtGui import QImage

    converted = image.convertToFormat(QImage.Format.Format_RGB888)
    width = converted.width()
    height = converted.height()
    stride = converted.bytesPerLine()
    data = bytes(converted.constBits())
    pixels: list[RGB] = []
    row_len = width * 3
    for row in range(height):
        start = row * stride
        line = data[start : start + row_len]
        for col in range(width):
            off = col * 3
            pixels.append((line[off], line[off + 1], line[off + 2]))
    return tuple(pixels)


def logical_region_to_physical(
    region: Region,
    screen_geo: Region,
    virtual_physical_origin: tuple[int, int],
    dpr: float,
) -> Region:
    """Map a clamped logical region to physical (device) pixel coordinates.

    `virtual_physical_origin` is the physical-pixel origin of the whole
    virtual screen (SM_XVIRTUALSCREEN/SM_YVIRTUALSCREEN). The logical
    virtual origin is approximated as that origin divided by the primary
    scale — exact for single-scale setups (the supported v1 case).
    """
    cx, cy, cw, ch = region
    gx, gy = screen_geo[0], screen_geo[1]
    vx_phys, vy_phys = virtual_physical_origin
    logical_vx = vx_phys / dpr
    logical_vy = vy_phys / dpr
    screen_phys_x = vx_phys + round((gx - logical_vx) * dpr)
    screen_phys_y = vy_phys + round((gy - logical_vy) * dpr)
    return (
        screen_phys_x + round((cx - gx) * dpr),
        screen_phys_y + round((cy - gy) * dpr),
        max(1, round(cw * dpr)),
        max(1, round(ch * dpr)),
    )


def _capture_windows_gdi(physical: Region, origin: tuple[int, int], dpr: float) -> ScreenFrame:
    """BitBlt the composited desktop (sees layered windows QScreen misses)."""
    import ctypes
    import ctypes.wintypes

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32),
            ("biWidth", ctypes.c_int32),
            ("biHeight", ctypes.c_int32),
            ("biPlanes", ctypes.c_uint16),
            ("biBitCount", ctypes.c_uint16),
            ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32),
            ("biXPelsPerMeter", ctypes.c_int32),
            ("biYPelsPerMeter", ctypes.c_int32),
            ("biClrUsed", ctypes.c_uint32),
            ("biClrInteresting", ctypes.c_uint32),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    px, py, pw, ph = physical

    hdc_screen = user32.GetDC(0)
    if not hdc_screen:
        raise RuntimeError("Could not get a screen device context.")
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    hbitmap = gdi32.CreateCompatibleBitmap(hdc_screen, pw, ph)
    try:
        gdi32.SelectObject(hdc_mem, hbitmap)
        SRCCOPY = 0x00CC0020
        if not gdi32.BitBlt(hdc_mem, 0, 0, pw, ph, hdc_screen, px, py, SRCCOPY):
            raise RuntimeError("Screen BitBlt failed.")
        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = pw
        info.bmiHeader.biHeight = -ph  # top-down rows
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        buffer = ctypes.create_string_buffer(pw * ph * 4)
        lines = gdi32.GetDIBits(hdc_mem, hbitmap, 0, ph, buffer, ctypes.byref(info), 0)
        if lines != ph:
            raise RuntimeError("Screen GetDIBits failed.")
        raw = buffer.raw
    finally:
        gdi32.DeleteObject(hbitmap)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(0, hdc_screen)

    pixels = tuple((raw[i + 2], raw[i + 1], raw[i]) for i in range(0, pw * ph * 4, 4))
    return ScreenFrame(pw, ph, pixels, origin_x=origin[0], origin_y=origin[1], pixel_scale=dpr)


class QtScreenCapture:
    """Production capture: GDI BitBlt on Windows, QScreen elsewhere."""

    def capture(self, region: Region) -> ScreenFrame:
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        if app is None:
            raise RuntimeError("Qt application is not running; cannot capture screen.")
        x, y, w, h = (int(v) for v in region)
        center = QPoint(x + max(1, w) // 2, y + max(1, h) // 2)
        screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
        if screen is None:
            raise RuntimeError("No screen available for capture.")
        geo = screen.geometry()
        clamped = clamp_region_to_screen(region, (geo.x(), geo.y(), geo.width(), geo.height()))
        if clamped is None:
            return ScreenFrame(0, 0, (), origin_x=x, origin_y=y)
        cx, cy, cw, ch = clamped
        dpr = float(screen.devicePixelRatio() or 1.0)
        if sys.platform == "win32":
            # QScreen.grabWindow(0) misses layered windows on Windows, so
            # capture the composited desktop with GDI BitBlt instead.
            import ctypes

            user32 = ctypes.windll.user32
            virtual_origin = (
                user32.GetSystemMetrics(76),  # SM_XVIRTUALSCREEN
                user32.GetSystemMetrics(77),  # SM_YVIRTUALSCREEN
            )
            physical = logical_region_to_physical(
                clamped,
                (geo.x(), geo.y(), geo.width(), geo.height()),
                virtual_origin,
                dpr,
            )
            return _capture_windows_gdi(physical, (cx, cy), dpr)
        # grabWindow takes logical (device-independent) coordinates; the
        # returned pixmap is in device pixels, hence pixel_scale=dpr below.
        grab_x = cx - geo.x()
        grab_y = cy - geo.y()
        grab_w = cw
        grab_h = ch
        pixmap = screen.grabWindow(0, grab_x, grab_y, grab_w, grab_h)
        image = pixmap.toImage()
        pixels = pixels_from_qimage(image)
        return ScreenFrame(
            image.width(),
            image.height(),
            pixels,
            origin_x=cx,
            origin_y=cy,
            pixel_scale=dpr,
        )
