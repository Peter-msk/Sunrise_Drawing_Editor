"""Pixel-exact detection of optional PNG content bounds.

Only the *output canvas* is cropped. PDF, CAD objects, and rendered pixels are
never edited. Ambiguous and very small content falls back to the full page.
"""
from __future__ import annotations

import tempfile

from PIL import Image

from .raster_buffer import colored_bbox as _colored_bbox
from .rust_raster import scan_ink_native
from .tiles import raster_stripes, save_png_tiled


def pixel_ink_bbox(pixels, width, height, *, transparent):
    """Apply the same crop rules to a complete, tightly packed pixmap."""
    bounds = _ContentBounds(width, transparent)
    bounds.add_stripe(pixels, 0, height)
    return bounds.crop(height)


def _union(existing, incoming, y_offset):
    if incoming is None:
        return existing
    a, b, c, d = incoming
    incoming = (a, b + y_offset, c, d + y_offset)
    if existing is None:
        return incoming
    return (min(existing[0], incoming[0]), min(existing[1], incoming[1]),
            max(existing[2], incoming[2]), max(existing[3], incoming[3]))


def find_content_crop(page, full_width: int, full_height: int, *,
                      progress=None, cancelled=None, transparent=True):
    """Detect the exact bbox from full-resolution, bounded-memory scanlines.

    A small downsampled preview can miss hairline art, fine annotations or
    barely visible labels that belong to the drawing. Reuse the established
    tiled rasterizer for both the scan and export. This costs an additional
    render pass *only when large-PNG cropping is enabled*, but means no ink
    pixel can be discarded by sampling. Existing blank/ambiguous fallbacks
    remain unchanged. Progress and cancellation cover the scan as well.
    """
    rect = page.rect
    if (rect.is_empty or rect.width <= 0 or rect.height <= 0 or
            full_width <= 0 or full_height <= 0):
        return None
    bounds = _ContentBounds(full_width, transparent)
    for y0, y1, stripe in raster_stripes(page, full_width, full_height,
                                         transparent=transparent, progress=progress,
                                         cancelled=cancelled):
        bounds.add_stripe(stripe, y0, y1)
    return bounds.crop(full_height)


def _scan_stripe_python(stripe, width, rows, transparent, skip_color):
    with Image.frombytes('RGBA' if transparent else 'RGB', (width, rows), stripe) as image:
        alpha_bbox = None
        partially_clear = False
        if transparent:
            with image.getchannel('A') as alpha:
                partially_clear = alpha.getextrema()[0] < 255
                alpha_bbox = alpha.getbbox()
        color_bbox = None if skip_color or partially_clear else _colored_bbox(image)
    return alpha_bbox, color_bbox, partially_clear


class _ContentBounds:
    def __init__(self, width, transparent):
        self.width = width
        self.transparent = transparent
        self.alpha = None
        self.color = None
        self.partially_clear = False

    def add_stripe(self, stripe, first, last):
        args = (stripe, self.width, last - first, self.transparent, self.partially_clear)
        result = scan_ink_native(*args)
        if result is None:
            result = _scan_stripe_python(*args)
        alpha, color, partially_clear = result
        self.alpha = _union(self.alpha, alpha, first)
        self.color = _union(self.color, color, first)
        self.partially_clear |= partially_clear

    def crop(self, height):
        bbox = self.alpha if self.partially_clear else self.color
        if (not bbox or bbox == (0, 0, self.width, height)
                or bbox[2] - bbox[0] < self.width * .15
                or bbox[3] - bbox[1] < height * .15):
            return None
        return bbox


def save_png_tiled_crop_single_pass(page, stream, full_width: int,
                                    full_height: int, dpi: int, *,
                                    scratch_dir, progress=None, cancelled=None, transparent=True):
    """Render once, detect exact content bounds, then encode cached RGB(A) rows.

    For large PNGs the previous exact-trim path traversed the
    expensive full-resolution PDF twice. Keep one temporary disk-backed row
    spool (never the entire bitmap in RAM), scan those RGB(A) rows for the
    original alpha/color bbox, and feed the unmodified bytes to the existing
    PNG stripe encoder. The scratch file is deleted on normal/error/cancel.
    """
    if full_width <= 0 or full_height <= 0:
        raise ValueError('Invalid source dimensions')
    bounds = _ContentBounds(full_width, transparent)
    parts = []
    with tempfile.TemporaryFile(mode='w+b', prefix='.drawing-rgba-' if transparent else '.drawing-rgb-',
                                dir=scratch_dir) as raw:
        # Scanning RGB(A) must follow the exact legacy content-bound rules.
        scan_progress = (lambda p: progress(p * .5)) if progress else None
        for y0, y1, stripe in raster_stripes(
                page, full_width, full_height, transparent=transparent,
                progress=scan_progress, cancelled=cancelled):
            if cancelled and cancelled():
                raise InterruptedError('이미지 추출이 취소되었습니다.')
            raw.write(stripe)
            parts.append((y0, y1, len(stripe)))
            bounds.add_stripe(stripe, y0, y1)
        bbox = bounds.crop(full_height)
        if bbox is None:
            left = top = 0
            width, height = full_width, full_height
            selection = None
        else:
            left, top, right, bottom = bbox
            width, height = right-left, bottom-top
            selection = (left, top, full_width, full_height)
        raw.seek(0)

        def saved_stripes():
            for y0, y1, size in parts:
                if cancelled and cancelled():
                    raise InterruptedError('이미지 추출이 취소되었습니다.')
                data = raw.read(size)
                if len(data) != size:
                    raise OSError('Temporary PNG stripe data was truncated')
                yield y0, y1, data

        encode_progress = (lambda p: progress(.5 + p*.5)) if progress else None
        save_png_tiled(page, stream, width, height, dpi, progress=encode_progress,
                       cancelled=cancelled, transparent=transparent,
                       source_rect=selection, cached_stripes=saved_stripes())
