"""Parity tests for the optional Rust PNG row packer."""

import io
import random
import unittest
from unittest.mock import patch

import fitz
from PIL import Image

from drawing_editor import raster_buffer, rust_raster, tiles, trim


class RustRasterTests(unittest.TestCase):
    def setUp(self):
        self.pack = rust_raster.png_row_packer()
        if self.pack is None:
            self.skipTest('Build the optional Rust raster library first')

    def test_cropped_rows_match_python_for_both_buffer_types_and_channel_counts(self):
        for channels in (3, 4):
            for source_type in (bytes, bytearray):
                with self.subTest(channels=channels, source_type=source_type):
                    stripe = source_type(range(9 * 7 * channels))
                    args = (stripe, 9, channels, 2, 3, 4, 6 * channels)
                    self.assertEqual(
                        rust_raster.pack_png_rows_native(*args),
                        raster_buffer._pack_png_rows_python(*args),
                    )

    def test_abi_rejects_truncated_source_and_overflow_without_writing(self):
        import ctypes
        source = (ctypes.c_ubyte * 3)(0, 128, 255)
        target = (ctypes.c_ubyte * 4)(42, 42, 42, 42)
        for source_len, row in ((2, 0), (3, ctypes.c_size_t(-1).value)):
            self.assertEqual(self.pack(source, source_len, target, 4, 3, 0, row, 1, 3), 0)
            self.assertEqual(bytes(target), bytes([42] * 4))

    def test_complete_cropped_pdf_png_is_byte_identical(self):
        with fitz.open() as document:
            page = document.new_page(width=180, height=210)
            page.draw_rect(fitz.Rect(24, 30, 120, 171), fill=(0.2, 0.4, 0.6), fill_opacity=0.6)
            for transparent in (False, True):
                with self.subTest(transparent=transparent):
                    settings = dict(transparent=transparent, source_rect=(17, 43, 360, 1200))
                    native_output = io.BytesIO()
                    with patch.object(rust_raster, 'rgba_row_packer', return_value=None), \
                            patch.object(rust_raster, 'png_row_packer', return_value=self.pack) as native:
                        tiles.save_png_tiled(page, native_output, 300, 1100, 144, **settings)
                        self.assertGreater(native.call_count, 1)
                    fallback_output = io.BytesIO()
                    with patch.object(rust_raster, 'rgba_row_packer', return_value=None), \
                            patch.object(rust_raster, 'png_row_packer', return_value=None):
                        tiles.save_png_tiled(page, fallback_output, 300, 1100, 144, **settings)
                    self.assertEqual(native_output.getvalue(), fallback_output.getvalue())


class RasterFallbackTests(unittest.TestCase):
    def test_missing_library_preserves_filter_bytes_and_crop(self):
        with patch.object(rust_raster, 'png_row_packer', return_value=None):
            self.assertEqual(
                raster_buffer.pack_png_rows(bytes(range(12)), 2, 3, 1, 0, 2, 3),
                bytearray([0, 3, 4, 5, 0, 9, 10, 11]),
            )


class RustInkTests(unittest.TestCase):
    def setUp(self):
        if rust_raster.ink_scanner() is None:
            self.skipTest('Build the optional Rust ink scanner first')

    def test_bounds_match_pillow_for_sparse_rgb_and_alpha(self):
        rng = random.Random(24072)
        for channels in (3, 4):
            for background in (0, 255):
                for sample in range(80):
                    width, rows = rng.randint(1, 41), rng.randint(1, 20)
                    stripe = bytearray([background]) * (width * rows * channels)
                    for _ in range(sample % 17):
                        offset = rng.randrange(width * rows) * channels
                        stripe[offset:offset + channels] = bytes(
                            rng.choice((0, 1, 254, 255)) for _ in range(channels)
                        )
                    if sample % 2:
                        stripe = bytes(stripe)
                    for skip_color in (False, True):
                        args = stripe, width, rows, channels == 4, skip_color
                        self.assertEqual(rust_raster.scan_ink_native(*args), trim._scan_stripe_python(*args))

    def test_later_transparency_keeps_earlier_opaque_white_ink(self):
        bounds = trim._ContentBounds(5, True)
        bounds.add_stripe(bytes([255] * 20), 0, 1)
        bounds.add_stripe(bytes([0] * 20), 1, 2)
        self.assertEqual(bounds.crop(2), (0, 0, 5, 1))

    def test_two_pass_and_single_pass_match_fallback(self):
        with fitz.open() as document:
            page = document.new_page(width=300, height=400)
            page.draw_rect(fitz.Rect(30, 100, 240, 290), fill=(0.2, 0.4, 0.6), fill_opacity=0.5)
            for transparent in (False, True):
                results = []
                for scan in (trim.scan_ink_native, lambda *_: None):
                    with patch.object(trim, 'scan_ink_native', side_effect=scan) as scanner:
                        out = io.BytesIO()
                        bbox = trim.find_content_crop(page, 600, 800, transparent=transparent)
                        trim.save_png_tiled_crop_single_pass(
                            page, out, 600, 800, 144, scratch_dir=None, transparent=transparent
                        )
                        self.assertIsNotNone(bbox)
                        self.assertGreater(scanner.call_count, 2)
                        results.append((bbox, out.getvalue()))
                self.assertEqual(*results)


class RustAlphaPackingTests(unittest.TestCase):
    def setUp(self):
        if rust_raster.rgba_row_packer() is None:
            self.skipTest('Build the optional Rust alpha packer first')

    def test_all_channel_and_alpha_values_match_pillow_for_cropped_rows(self):
        pixels = bytes(value for alpha in range(256) for blue in range(256)
                       for value in (255 - blue, blue // 2, blue, alpha))
        with Image.frombytes('RGBa', (256, 256), pixels) as premultiplied:
            with premultiplied.convert('RGBA') as straight:
                expected = straight.tobytes()
        for left, first, rows, width in ((0, 0, 256, 256), (13, 7, 225, 130)):
            args = 256, 4, left, first, rows, width * 4
            self.assertEqual(
                rust_raster.pack_png_rows_native(pixels, *args, premultiplied=True),
                raster_buffer._pack_png_rows_python(expected, *args),
            )

    def test_fused_export_matches_pillow_fallback(self):
        with fitz.open() as document:
            page = document.new_page(width=180, height=210)
            page.draw_rect(fitz.Rect(24, 30, 120, 171), fill=(0.2, 0.4, 0.6), fill_opacity=0.6)
            native = io.BytesIO()
            fallback = io.BytesIO()
            options = dict(transparent=True, source_rect=(17, 43, 360, 1200))
            tiles.save_png_tiled(page, native, 300, 1100, 144, **options)
            with patch.object(rust_raster, 'rgba_row_packer', return_value=None):
                tiles.save_png_tiled(page, fallback, 300, 1100, 144, **options)
            self.assertEqual(native.getvalue(), fallback.getvalue())
