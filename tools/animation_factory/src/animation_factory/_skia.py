"""Native Skia CPU renderer. Imported only when explicitly selected."""

from __future__ import annotations

from functools import lru_cache
from typing import Iterable

from PIL import Image
import skia

from .canvas import Draw
from .model import Box, Face, metrics


def _color(rgb: str) -> int:
    return 0xff000000 | int(rgb[1:], 16)


def _rect(box: Box) -> skia.Rect:
    return skia.Rect.MakeXYWH(box.x, box.y, box.w, box.h)


@lru_cache(maxsize=16)
def _typeface(face: Face) -> skia.Typeface:
    # Loading the exact file and collection member avoids system font fallback.
    manager = skia.FontMgr.New_Custom_Empty()
    result = manager.makeFromFile(str(face.path), face.index)
    if result is None:
        raise OSError(f'cannot open font {face.path} at index {face.index}')
    return result


@lru_cache(maxsize=512)
def _text(face: Face, size: float, text: str) -> skia.TextBlob:
    font = skia.Font(_typeface(face), size)
    font.setSubpixel(True)
    font.setHinting(skia.FontHinting.kNone)
    font.setLinearMetrics(True)
    # The simple Skia run has unkerned advances. Preserve the layout width
    # measured by Canvas, including kerning and fractional font sizes.
    advance = font.measureText(text)
    if advance:
        font.setScaleX(metrics(face, size, text)[0] / advance)
    return skia.TextBlob.MakeFromString(text, font)


def _draw(g: skia.Canvas, op: Draw) -> None:
    s = op.state
    for box, radius in s.clips:
        g.clipRRect(skia.RRect.MakeRectXY(_rect(box), radius, radius), True)
    g.translate(s.tx, s.ty)
    g.rotate(s.angle)
    g.scale(s.scale, s.scale)
    paint = skia.Paint(AntiAlias=True)
    alpha = round(255 * s.opacity)
    paint.setAlpha(alpha)

    if op.kind == 'text':
        text, left, baseline, size, face = op.args
        paint.setColor(_color(op.fill))
        paint.setAlpha(alpha)
        g.drawTextBlob(_text(face, size, text), left, baseline, paint)
    elif op.kind == 'image':
        image, box = op.args
        if not box.w or not box.h:
            return
        # Interpolate premultiplied pixels so hidden RGB cannot bleed through.
        pixels = image.convert('RGBA').convert('RGBa').tobytes()
        source = skia.Image.frombytes(pixels, image.size, skia.kRGBA_8888_ColorType,
                                      skia.kPremul_AlphaType)
        g.drawImageRect(source, _rect(box), skia.SamplingOptions(skia.FilterMode.kLinear), paint)
    elif op.kind == 'gradient':
        b, start, end, vertical, radius = op.args
        if not b.w or not b.h:
            return
        stop = (b.x, b.bottom) if vertical else (b.right, b.y)
        paint.setShader(skia.GradientShader.MakeLinear([(b.x, b.y), stop],
                                                       [_color(start), _color(end)]))
        g.drawRoundRect(_rect(b), radius, radius, paint)
    elif op.kind in ('line', 'polygon', 'circle', 'rect'):
        path = skia.Path()
        if op.kind == 'rect':
            b, radius = op.args
            path.addRoundRect(_rect(b), radius, radius)
        elif op.kind == 'circle':
            path.addCircle(*op.args)
        else:
            path.addPoly(op.args[0], op.kind == 'polygon')
            paint.setStrokeCap(skia.Paint.kRound_Cap)
            paint.setStrokeJoin(skia.Paint.kRound_Join)
        stroke = op.stroke and op.width > 0
        if op.fill and stroke and alpha < 255:
            # Overlapping fill and stroke share a single instruction opacity.
            bounds = path.getBounds().makeOutset(op.width / 2, op.width / 2)
            g.saveLayerAlpha(bounds, alpha)
            alpha = 255
        if op.fill:
            paint.setColor(_color(op.fill))
            paint.setAlpha(alpha)
            g.drawPath(path, paint)
        if stroke:
            paint.setStyle(skia.Paint.kStroke_Style)
            paint.setStrokeWidth(op.width)
            paint.setColor(_color(op.stroke))
            paint.setAlpha(alpha)
            g.drawPath(path, paint)
    else:
        raise ValueError(f'unknown draw command: {op.kind}')


def render(size: tuple[int, int], background: str, ops: Iterable[Draw]) -> Image.Image:
    """Draw into an explicitly RGBA buffer, independent of native channel order."""
    info = skia.ImageInfo.Make(*size, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    pixels = bytearray(info.computeMinByteSize())
    surface = skia.Surface.MakeRasterDirect(info, pixels)
    g = surface.getCanvas()
    g.clear(_color(background))
    for op in ops:
        count = g.save()
        _draw(g, op)
        g.restoreToCount(count)
    return Image.frombytes('RGB', size, pixels, 'raw', 'RGBX')
