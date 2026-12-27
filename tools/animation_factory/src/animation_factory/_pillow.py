"""Pillow CPU renderer using antialiased coverage masks local to each draw."""

from __future__ import annotations

from functools import lru_cache
import math
from typing import Iterable

from PIL import Image, ImageChops, ImageDraw

from .canvas import Draw, State
from .model import Box, Face, font_at, metrics


def _text_box(op: Draw) -> tuple[Box, int]:
    text, left, baseline, size, face = op.args
    # Rasterize near the final pixel size but keep the logical advance and
    # baseline even when rounding the FreeType size changes the metrics.
    n = max(1, round(size * op.state.scale))
    length, (x, y, r, b) = metrics(face, n, text)
    sy = size / n
    sx = metrics(face, size, text)[0] / length if length else sy
    return Box(left + x * sx, baseline + y * sy, (r - x) * sx, (b - y) * sy), n


@lru_cache(maxsize=128)
def _glyphs(face: Face, n: int, text: str) -> Image.Image:
    x, y, r, b = metrics(face, n, text)[1]
    mask = Image.new('L', (round(r - x), round(b - y)))
    ImageDraw.Draw(mask).text((-x, -y), text, font=font_at(face, n), anchor='ls', fill=255)
    return mask


def _inverse(s: State, b: Box):
    """Map destination pixel coordinates to the unit square of the source."""
    x, y = s.point(b.x, b.y)
    angle = math.radians(s.angle)
    c, t = math.cos(angle) / s.scale, math.sin(angle) / s.scale
    return ((c / b.w, t / b.w, -(c * x + t * y) / b.w),
            (-t / b.h, c / b.h, (t * x - c * y) / b.h))


def _sample(source: Image.Image, s: State, box: Box, size) -> Image.Image:
    if not s.angle % 360:
        bounds = s.bounds(box)
        if (round(bounds.x), round(bounds.y), round(bounds.w), round(bounds.h)) == (0, 0, *size):
            if source.size == size:
                return source
            return source.resize(size, Image.Resampling.LANCZOS)
    u, v = _inverse(s, box)
    matrix = tuple(x * source.width for x in u) + tuple(y * source.height for y in v)
    return source.transform(size, Image.Transform.AFFINE, matrix, Image.Resampling.BICUBIC)


def _gradient(op: Draw, s: State, size) -> Image.Image:
    b, start, end, vertical, _ = op.args
    ramp = Image.new('RGB', (2, 1), start)
    ramp.paste(end, (1, 0, 2, 1))
    a, b, offset = _inverse(s, b)[int(vertical)]
    # Only interpolate a single row/column for axis-aligned gradients.
    strip = (1 if a == 0 else size[0], 1 if b == 0 else size[1])
    result = ramp.transform(strip, Image.Transform.AFFINE, (a, b, offset + .5, 0, 0, .5),
                            Image.Resampling.BILINEAR)
    return result if strip == size else result.resize(size, Image.Resampling.NEAREST)


def _rounded(draw: ImageDraw.ImageDraw, s: State, b: Box, radius: float, color: int):
    radius = min(max(0, radius), b.w / 2, b.h / 2)
    if not s.angle % 360:
        x, y = s.point(b.x, b.y)
        r, bot = s.point(b.right, b.bottom)
        # Pillow rectangles include both endpoints, unlike logical boxes.
        bounds = round(x), round(y), round(r) - 1, round(bot) - 1
        if bounds[0] <= bounds[2] and bounds[1] <= bounds[3]:
            draw.rounded_rectangle(bounds, round(radius * s.scale), fill=color)
        return
    # Approximate only the arcs, in device space, without rotating an entire
    # source bitmap. This also works for heavily cropped rectangles.
    points = []
    steps = min(128, max(1, math.ceil(math.sqrt(radius * s.scale))))
    corners = ((b.right - radius, b.bottom - radius), (b.x + radius, b.bottom - radius),
               (b.x + radius, b.y + radius), (b.right - radius, b.y + radius))
    for quadrant, (x, y) in enumerate(corners):
        for i in range(steps + 1):
            angle = (quadrant + i / steps) * math.pi / 2
            points.append(s.point(x + radius * math.cos(angle), y + radius * math.sin(angle)))
    draw.polygon(points, fill=color)


def _mask(size, s: State, paint) -> Image.Image:
    """Supersample geometry, keeping temporary storage bounded for large panels."""
    aa = 4 if size[0] * size[1] < 200_000 else 2
    mask = Image.new('L', (size[0] * aa, size[1] * aa))
    paint(ImageDraw.Draw(mask), State(s.tx * aa, s.ty * aa, s.scale * aa, s.angle))
    return mask.resize(size, Image.Resampling.BOX)


def _shape(op: Draw, s: State, size):
    """Return the color and combined coverage of fill and centered stroke."""
    def path(draw, t):
        points = [t.point(x, y) for x, y in op.args[0]]
        if op.kind == 'polygon':
            draw.polygon(points, fill=255)
        else:
            width = max(1, round(op.width * t.scale))
            draw.line(points, fill=255, width=width, joint='curve')
            for x, y in (points[0], points[-1]):
                left, top = round(x - width / 2), round(y - width / 2)
                draw.ellipse((left, top, left + width - 1, top + width - 1), fill=255)

    if op.kind in ('line', 'polygon'):
        return op.fill or op.stroke, _mask(size, s, path)

    def outline(draw, t, inset, value):
        if op.kind == 'circle':
            x, y, radius = op.args
            x, y = t.point(x, y)
            r = (radius - inset) * t.scale
            if r >= .5:
                draw.ellipse((round(x - r), round(y - r), round(x + r) - 1,
                              round(y + r) - 1), fill=value)
        else:
            b, radius = op.args
            if min(b.w, b.h) > inset * 2:
                _rounded(draw, t, b.inset(inset), radius - inset if radius else 0, value)

    half = op.width / 2 if op.stroke and op.width > 0 else 0

    def coverage(draw, t):
        outline(draw, t, -half, 255)
        if not op.fill:
            outline(draw, t, half, 0)

    mask = _mask(size, s, coverage)
    if not half or not op.fill:
        return op.fill or op.stroke, mask
    color = Image.new('RGB', size, op.stroke)
    color.paste(op.fill, (0, 0), _mask(size, s, lambda d, t: outline(d, t, half, 255)))
    return color, mask


def _bounds(op: Draw) -> Box:
    s = op.state
    if op.kind in ('line', 'polygon'):
        xs, ys = zip(*(s.point(x, y) for x, y in op.args[0]))
        box = Box(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
    elif op.kind == 'circle':
        x, y, radius = op.args
        x, y = s.point(x, y)
        r = radius * s.scale
        box = Box(x - r, y - r, 2 * r, 2 * r)
    elif op.kind in ('rect', 'gradient'):
        box = s.bounds(op.args[0])
    else:
        raise ValueError(f'unknown draw command: {op.kind}')
    return box.inset(-op.width * s.scale / 2) if op.stroke and op.width > 0 else box


def _draw(frame: Image.Image, op: Draw, screen: Box) -> None:
    state = op.state
    if op.kind == 'text':
        box, n = _text_box(op)
        bounds = state.bounds(box)
    elif op.kind == 'image':
        image, box = op.args
        bounds = state.bounds(box)
    else:
        if op.kind != 'gradient' and not (op.fill or (op.stroke and op.width > 0)):
            return
        bounds = _bounds(op)
    if op.kind in ('text', 'image', 'gradient'):
        source = op.args[0] if op.kind == 'gradient' else box
        if not source.w or not source.h:
            return

    visible = bounds.intersection(screen)
    for clip, _ in state.clips:
        visible = visible.intersection(clip)
    if not visible.w or not visible.h:
        return
    x, y = math.floor(visible.x), math.floor(visible.y)
    size = math.ceil(visible.right) - x, math.ceil(visible.bottom) - y
    s = State(state.tx - x, state.ty - y, state.scale, state.angle)
    if op.kind == 'text':
        text, _, _, _, face = op.args
        color, mask = op.fill, _sample(_glyphs(face, n, text), s, box, size)
    elif op.kind == 'image':
        color = _sample(image if image.mode == 'RGBA' else image.convert('RGBA'), s, box, size)
        mask = color.getchannel('A')
    elif op.kind == 'gradient':
        b, _, _, _, radius = op.args
        color = _gradient(op, s, size)
        mask = _mask(size, s, lambda d, t: _rounded(d, t, b, radius, 255))
    else:
        color, mask = _shape(op, s, size)
    for clip, radius in state.clips:
        if not radius and clip.contains(Box(x, y, *size)):
            continue
        edge = _mask(size, State(-x, -y), lambda d, t: _rounded(d, t, clip, radius, 255))
        mask = ImageChops.multiply(mask, edge)
    if state.opacity != 1:
        mask = mask.point(lambda a: round(a * state.opacity))
    frame.paste(color, (x, y), mask)


def render(size: tuple[int, int], background: str, ops: Iterable[Draw]) -> Image.Image:
    frame = Image.new('RGB', size, background)
    screen = Box(0, 0, *size)
    for op in ops:
        _draw(frame, op, screen)
    return frame
