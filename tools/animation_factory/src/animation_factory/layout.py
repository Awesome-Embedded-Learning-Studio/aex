"""Stateless layout in logical pixels. All coordinates stay local to the canvas group."""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Sequence

from .canvas import Canvas
from .model import Box

__all__ = ['fr', 'row', 'column', 'grid', 'align', 'stack', 'wrap_text', 'paragraph']


@dataclass(frozen=True)
class _Fraction:
    weight: float


def fr(weight: float = 1) -> _Fraction:
    """Take a weighted share of the space left after fixed sizes and gaps."""
    if not math.isfinite(weight) or weight <= 0:
        raise ValueError('a fraction requires a positive finite weight')
    return _Fraction(weight)


_Tracks = int | Sequence[float | _Fraction]
# Keep adjacent punctuation with a whole word, not only its final character.
_PROSE = re.compile(r'[（《「『“(]*(?:[a-zA-Z0-9_]+|.)[，。！？；：、）》」』”,.!?:)]*')


def _tracks(length: float, tracks: _Tracks, gap: float, justify: str):
    if isinstance(tracks, int):
        tracks = (fr(),) * tracks
    if not tracks or not math.isfinite(gap) or gap < 0:
        raise ValueError('provide at least one track and a non-negative finite gap')
    if justify not in ('start', 'center', 'end', 'between'):
        raise ValueError(f'invalid justification: {justify}')
    fixed = [t for t in tracks if not isinstance(t, _Fraction)]
    if any(t < 0 or not math.isfinite(t) for t in fixed):
        raise ValueError('track sizes must be non-negative and finite')
    free = length - sum(fixed) - gap * (len(tracks) - 1)
    if free < -1e-8:
        raise ValueError(f'tracks and gaps exceed available space by {-free:g}px')
    free = max(0., free)
    weight = sum(t.weight for t in tracks if isinstance(t, _Fraction))
    unused = 0. if weight else free
    if justify == 'between' and len(tracks) > 1:
        gap += unused / (len(tracks) - 1)
    pos = unused * {'start': 0, 'center': .5, 'end': 1, 'between': 0}[justify]
    for t in tracks:
        size = free * (t.weight / weight) if isinstance(t, _Fraction) else t
        yield pos, size
        pos += size + gap


def row(box: Box, tracks: _Tracks, *, gap=0., justify='start') -> tuple[Box, ...]:
    """Split horizontally. Use 3 for equal columns or [120, fr(), fr(2)] for mixed widths."""
    return tuple(Box(box.x + offset, box.y, w, box.h)
                 for offset, w in _tracks(box.w, tracks, gap, justify))


def column(box: Box, tracks: _Tracks, *, gap=0., justify='start') -> tuple[Box, ...]:
    """Split vertically. Justify fixed tracks with start, center, end or between."""
    return tuple(Box(box.x, box.y + offset, box.w, h)
                 for offset, h in _tracks(box.h, tracks, gap, justify))


def grid(box: Box, columns: _Tracks, rows: _Tracks, *, gap=0.) -> tuple[Box, ...]:
    """Return cells in row-major order. Gap may be a scalar or an (x, y) pair."""
    gx, gy = gap if isinstance(gap, tuple) else (gap, gap)
    xs = row(box, columns, gap=gx)
    ys = column(box, rows, gap=gy)
    return tuple(Box(x.x, y.y, x.w, y.h) for y in ys for x in xs)


def align(box: Box, width: float, height: float, *, x=.5, y=.5) -> Box:
    """Align matching fractional anchors. (0, 0) is top left, (1, 1) bottom right."""
    return Box(box.x + (box.w - width) * x, box.y + (box.h - height) * y, width, height)


def stack(box: Box, sizes: Sequence[tuple[float, float]], *, x=.5, y=.5,
          dx=0., dy=0.) -> tuple[Box, ...]:
    """Overlay layers in input order, optionally shifting each successive layer."""
    return tuple(align(box, w, h, x=x, y=y).move(i * dx, i * dy)
                 for i, (w, h) in enumerate(sizes))


def wrap_text(c: Canvas, text: str, width: float, size=38., font='body') -> tuple[str, ...]:
    """Greedy prose wrapping with hard breaks, ASCII words and CJK punctuation.

    Whitespace at a soft break is discarded. Split an oversized word rather
    than reducing the font size. Raise if even one character cannot fit.
    """
    if not math.isfinite(width) or width <= 0:
        raise ValueError('line width must be positive and finite')

    def fits(s):
        return c.measure(s, size, font) <= width

    lines = []
    for part in text.replace('\r\n', '\n').split('\n'):
        line = ''
        for token in _PROSE.findall(part):
            if fits(line + token):
                line += token
                continue
            if token.isspace():
                continue
            if line.strip():
                lines.append(line.rstrip())
            line = ''
            if fits(token):
                line = token
                continue
            for char in token:
                if not fits(line + char):
                    if not fits(char):
                        raise ValueError(f'character {char!r} exceeds line width {width:g}')
                    lines.append(line)
                    line = ''
                line += char
        lines.append(line.rstrip())
    return tuple(lines)


def paragraph(c: Canvas, box: Box, text: str, size=38., color=None, *, font='body',
              align='left', valign='top', line_height=None, tag='') -> tuple[Box, ...]:
    """Draw wrapped prose and return each logical line box, including blank lines."""
    if align not in ('left', 'center', 'right') or valign not in ('top', 'center', 'bottom'):
        raise ValueError('invalid paragraph alignment')
    step = size * 1.35 if line_height is None else line_height
    if not math.isfinite(step) or step <= 0:
        raise ValueError('line height must be positive and finite')
    lines = wrap_text(c, text, box.w, size, font)
    height = size + (len(lines) - 1) * step
    if height > box.h + 1e-8:
        raise ValueError(f'paragraph needs {height:g}px, available height is {box.h:g}px')
    x = {'left': box.x, 'center': box.cx, 'right': box.right}[align]
    y = box.y + (box.h - height) * {'top': 0, 'center': .5, 'bottom': 1}[valign] + size / 2
    return tuple(c.text(line, x, y + i * step, size, color, font=font, align=align, tag=tag)
                 for i, line in enumerate(lines))
