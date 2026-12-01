"""Optional, versioned Rust backend for PNG raster operations."""

import ctypes
import sys
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _raster_library():
    names = {
        'win32': 'sunrise_drawing_raster.dll',
        'linux': 'libsunrise_drawing_raster.so',
    }
    name = names.get(sys.platform)
    if name is None:
        return None
    if getattr(sys, 'frozen', False):
        directory = Path(__file__).resolve().parent
    else:
        directory = Path(__file__).resolve().parents[1] / 'native' / 'drawing_raster' / 'target' / 'release'
    try:
        # Keep the GIL while Rust borrows a mutable Python bytearray.
        return ctypes.PyDLL(str(directory / name))
    except OSError:
        return None


@lru_cache(maxsize=1)
def png_row_packer():
    return _png_packer('sunrise_pack_png_rows_v1')


@lru_cache(maxsize=1)
def rgba_row_packer():
    return _png_packer('sunrise_pack_rgba_rows_v1')


def _png_packer(symbol):
    pack = getattr(_raster_library(), symbol, None)
    if pack is None:
        return None
    pack.argtypes = [
        ctypes.c_void_p, ctypes.c_size_t,
        ctypes.c_void_p, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t,
    ]
    pack.restype = ctypes.c_int
    return pack


def pack_png_rows_native(stripe, full_width, channels, left, top_offset, rows, rowbytes,
                         *, premultiplied=False):
    if type(stripe) not in (bytes, bytearray):
        return None
    if not all(type(value) is int for value in (full_width, channels, left, top_offset, rows, rowbytes)):
        return None
    if channels not in (3, 4) or full_width <= 0 or min(left, top_offset) < 0 or min(rows, rowbytes) <= 0:
        return None
    stride = full_width * channels
    column = left * channels
    if column + rowbytes > stride or (top_offset + rows - 1) * stride + column + rowbytes > len(stripe):
        return None

    if premultiplied and (channels != 4 or rowbytes % 4):
        return None
    pack = rgba_row_packer() if premultiplied else png_row_packer()
    if pack is None:
        return None
    encoded = bytearray((rowbytes + 1) * rows)
    source = _stripe_pointer(stripe)
    destination = (ctypes.c_ubyte * len(encoded)).from_buffer(encoded)
    if pack(source, len(stripe), destination, len(encoded), stride, column, top_offset, rows, rowbytes) != 1:
        return None
    return encoded


def _stripe_pointer(stripe):
    if type(stripe) is bytes:
        return ctypes.c_char_p(stripe)
    return (ctypes.c_ubyte * len(stripe)).from_buffer(stripe)


@lru_cache(maxsize=1)
def ink_scanner():
    scan = getattr(_raster_library(), 'sunrise_scan_ink_v1', None)
    if scan is None:
        return None
    scan.argtypes = [
        ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_uint8, ctypes.POINTER(ctypes.c_size_t),
    ]
    scan.restype = ctypes.c_int
    return scan


def scan_ink_native(stripe, width, rows, transparent, skip_color):
    scan = ink_scanner()
    channels = 4 if transparent else 3
    if (scan is None or type(stripe) not in (bytes, bytearray)
            or width <= 0 or rows <= 0 or width * rows * channels != len(stripe)):
        return None
    result = (ctypes.c_size_t * 9)()
    if scan(_stripe_pointer(stripe), len(stripe), width, rows, channels, skip_color, result) != 1:
        return None
    alpha = tuple(result[:4]) if result[3] else None
    color = tuple(result[4:8]) if result[7] else None
    return alpha, color, bool(result[8])
