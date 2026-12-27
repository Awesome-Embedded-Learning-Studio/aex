"""Pixel tests for the CPU backends, without reference images on disk."""

from importlib import import_module
from importlib.util import find_spec
import sys
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from animation_factory.canvas import Canvas
from animation_factory.model import Box, font_at
from animation_factory.raster import rasterize


class RasterInterfaceTest(unittest.TestCase):
    def test_skia_is_optional(self):
        with patch.dict(sys.modules, {'skia': None}):
            sys.modules.pop('animation_factory.raster', None)
            sys.modules.pop('animation_factory._skia', None)
            render = import_module('animation_factory.raster').rasterize
            c = Canvas(width=16, height=9)
            c.rect(Box(0, 0, 16, 9), '#abcdef')
            self.assertEqual(render(c).getpixel((0, 0)), (171, 205, 239))
            with self.assertRaisesRegex(RuntimeError, 'skia-python'):
                render(c, 'skia')

    def test_bad_backend_and_sizes(self):
        c = Canvas(width=8, height=8)
        with self.assertRaisesRegex(ValueError, 'backend'):
            rasterize(c, 'unknown')
        for size in ((0, 8), (8, -1), (1.2, 8), (8,), (1, 2, 3)):
            with self.subTest(size=size), self.assertRaises(ValueError):
                rasterize(c, size=size)


class PillowPixelsTest(unittest.TestCase):
    backend = 'pillow'

    def setUp(self):
        self.c = Canvas(width=120, height=100)
        self.c.background = '#000000'

    def frame(self, size=None):
        return rasterize(self.c, self.backend, size)

    def assertPixel(self, image, point, rgb, tolerance=1):
        actual = image.getpixel(point)
        for a, b in zip(actual, rgb, strict=True):
            self.assertAlmostEqual(a, b, delta=tolerance, msg=f'{point}: {actual} != {rgb}')

    def test_layer_order_letterboxing_and_repeatability(self):
        c = self.c
        with c.group(z=3):
            c.rect(Box(20, 10, 30, 40), '#ef3412')
            c.rect(Box(40, 20, 40, 40), '#4567ab')
        c.rect(Box(-100, -100, 400, 400), '#123456')
        original = c.ops.copy()
        im = self.frame()
        self.assertEqual((im.mode, im.size), ('RGB', (120, 100)))
        self.assertEqual(im.getpixel((30, 30)), (239, 52, 18))
        self.assertEqual(im.getpixel((45, 30)), (69, 103, 171))
        self.assertEqual(self.frame((300, 200)).getbbox(), (30, 0, 270, 200))
        self.assertEqual(self.frame((60, 100)).getbbox(), (0, 25, 60, 75))
        self.assertEqual(self.frame().tobytes(), im.tobytes())
        self.assertEqual(c.ops, original)

    def test_opacity_applies_once_per_instruction(self):
        c = self.c
        with c.group(opacity=.5):
            c.rect(Box(10, 10, 50, 50), '#ffffff', stroke='#ff0000', width=8)
            with c.group(opacity=.5):
                c.circle(55, 40, 20, '#0000ff')
        im = self.frame()
        self.assertPixel(im, (11, 30), (128, 0, 0))
        self.assertPixel(im, (22, 30), (128, 128, 128))
        self.assertPixel(im, (45, 40), (96, 96, 160))
        self.assertPixel(im, (70, 40), (0, 0, 64))

    def test_nested_world_clips_and_rotated_content(self):
        c = self.c
        with c.group(x=10, y=8, scale=2, clip=Box(0, 0, 40, 35), radius=8):
            with c.group(x=10, y=-6, clip=Box(0, 0, 34, 34), radius=8):
                with c.group(angle=32, origin=(10, 15)):
                    c.rect(Box(-50, -50, 140, 140), '#ffff00', radius=20)
        c.circle(110, 90, 5, '#00ffff')
        im = self.frame((300, 200))
        for x, y in ((88, 9), (31, 62), (29, 40), (50, 65)):
            self.assertPixel(im, (30 + 2 * x, 2 * y), (0, 0, 0))
        self.assertPixel(im, (130, 30), (255, 255, 0))
        self.assertPixel(im, (250, 180), (0, 255, 255))

    def test_rotated_paths_rounding_and_stroke(self):
        c = self.c
        with c.group(x=90, y=10, angle=90, scale=2):
            c.rect(Box(0, 0, 24, 12), '#ff0000', radius=6)
            c.line([(0, 20), (20, 20), (20, 26)], '#00ff00', width=3)
            c.polygon([(0, 30), (10, 30), (10, 40)], '#0000ff')
            c.circle(35, 10, 6, stroke='#ff00ff', width=2)
        im = self.frame()
        self.assertPixel(im, (78, 44), (255, 0, 0))
        self.assertPixel(im, (88, 11), (0, 0, 0))
        self.assertPixel(im, (50, 25), (0, 255, 0))
        self.assertPixel(im, (44, 50), (0, 255, 0))
        self.assertPixel(im, (24, 25), (0, 0, 255))
        self.assertPixel(im, (70, 80), (0, 0, 0))
        self.assertPixel(im, (82, 80), (255, 0, 255))

    def test_rotated_transparent_image_respects_original_alpha(self):
        src = Image.new('RGBA', (40, 10), (255, 0, 0, 128))
        src.paste((0, 255, 0, 0), (20, 0, 40, 10))
        with self.c.group(x=75, y=10, angle=90, opacity=.5):
            self.c.image(src, Box(0, 0, 60, 30))
        im = self.frame()
        self.assertPixel(im, (55, 20), (64, 0, 0))
        self.assertPixel(im, (55, 60), (0, 0, 0))
        self.assertEqual(im.getchannel('G').getextrema(), (0, 0))
        src.paste((0, 0, 255, 255), (0, 0, 40, 10))
        self.assertPixel(self.frame(), (55, 60), (0, 0, 128))
        self.assertPixel(im, (55, 60), (0, 0, 0))

    def test_gradient_space_clipping_and_empty_boxes(self):
        c = self.c
        with c.group(clip=Box(20, 0, 60, 100)):
            c.gradient(Box(0, 0, 100, 20), '#ff0000', '#0000ff', vertical=False)
        with c.group(x=110, y=35, angle=90, opacity=.5):
            c.gradient(Box(0, 0, 50, 100), '#ff0000', '#0000ff', radius=12)
            c.gradient(Box(0, 0, 0, 20), '#ffffff', '#ffffff')
            c.image(Image.new('RGB', (1, 1), 'white'), Box(0, 0, 20, 0))
        im = self.frame()
        self.assertPixel(im, (10, 10), (0, 0, 0))
        self.assertPixel(im, (25, 10), (190, 0, 65))
        self.assertPixel(im, (85, 60), (97, 0, 31))
        self.assertPixel(im, (35, 60), (33, 0, 95))
        self.assertPixel(im, (109, 36), (0, 0, 0))

    def test_text_baseline_and_logical_advance(self):
        for role in ('body', 'head', 'mono', 'bold'):
            with self.subTest(role=role):
                c = self.c = Canvas(width=560, height=120)
                c.background = '#000000'
                c.text('中英 AVAV 123 测试', 280, 54, 46, '#ffffff', font=role,
                       align='center', max_width=355)
                text, left, baseline, size, face = c.ops[0].args
                # A max-width constraint can yield a fractional logical size. An
                # integer reference loses up to half a pixel per full-width glyph.
                scale = 8
                ref = Image.new('L', (560 * scale, 120 * scale))
                ImageDraw.Draw(ref).text((left * scale, baseline * scale), text, fill=255,
                                         font=font_at(face, round(size * scale)), anchor='ls')
                self.assertLessEqual(c.measure(text, size, role), 355.01)
                actual = self.frame().getbbox()
                self.assertIsNotNone(actual)
                for a, b in zip(actual, ref.getbbox(), strict=True):
                    self.assertAlmostEqual(a, b / scale, delta=2.5)

    def test_rotating_text_about_an_anchor(self):
        c = self.c
        c.text('HAL', 55, 50, 26, align='center')
        original = self.frame().crop((0, 0, 100, 100))
        c.ops.clear()
        with c.group(angle=90, origin=(50, 50)):
            c.text('HAL', 55, 50, 26, align='center')
        expected = original.transpose(Image.Transpose.ROTATE_270).getbbox()
        for a, b in zip(self.frame().getbbox(), expected, strict=True):
            self.assertAlmostEqual(a, b, delta=1)


@unittest.skipUnless(find_spec('skia'), 'requires the optional skia-python package')
class SkiaPixelsTest(PillowPixelsTest):
    backend = 'skia'

    def test_native_paths_and_text(self):
        self.c.circle(80, 45, 18, '#ff0000')
        self.c.text('AV', 8, 50, 24)
        with patch.object(ImageDraw, 'Draw', side_effect=AssertionError('unexpected fallback')):
            im = self.frame()
        self.assertPixel(im, (80, 45), (255, 0, 0))
        self.assertIsNotNone(im.crop((0, 0, 55, 100)).getbbox())
