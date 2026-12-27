"""Composable title cards, labels, comparisons and animated numerical charts."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from .annotations import Path, underline
from .canvas import Canvas
from .layout import column, row
from .model import Box, clamp
from .motion import slide
from .widgets import card

__all__ = ['chapter', 'caption', 'comparison', 'Series', 'plot', 'bars', 'arc']


def chapter(c: Canvas, box: Box, title: str, *, kicker='', subtitle='', progress=1., accent=None):
    """Reveal a section heading and return the heading's advance box."""
    p, u = c.theme, clamp(progress)
    accent = accent or p.green
    size = min(box.h / 4, 96.)
    with c.group(opacity=u), slide(c, u, dy=22):
        if kicker:
            c.text(kicker, box.x, box.cy-size*1.23, size*.4, accent, font='head', max_width=box.w)
        heading = c.text(title, box.x, box.cy, size, p.ink, font='head', max_width=box.w)
        underline(c, heading, u, accent)
        if subtitle:
            c.text(subtitle, box.x, box.cy+size*1.36, size*.45, p.muted, max_width=box.w)
        return heading


def caption(c: Canvas, box: Box, text: str, *, color=None, size=36., progress=1.):
    """A lower third or inline note with a colored rule."""
    with c.group(opacity=progress):
        card(c, box)
        c.rect(Box(box.x, box.y+box.h*.16, 6, box.h*.68), color or c.theme.gold, 3)
        return c.text(text, box.x+c.theme.gap, box.cy, min(size, box.h*.65), color,
                      max_width=box.w-2*c.theme.gap)


def comparison(c: Canvas, box: Box, left: str, right: str, *, gap=None):
    """Draw paired panels, returning two content areas for user-defined painters."""
    gap = c.theme.gap if gap is None else gap
    areas = row(box, 2, gap=gap)
    content = []
    for b, title, color in zip(areas, (left, right), (c.theme.blue, c.theme.green)):
        card(c, b)
        inner = b.inset(c.theme.gap)
        c.text(title, inner.x, inner.y+25, 36, color, font='head', max_width=inner.w)
        c.line([(inner.x, inner.y+72), (inner.right, inner.y+72)], c.theme.rule, 2)
        content.append(Box(inner.x, inner.y+96, inner.w, inner.h-96))
    return tuple(content)


@dataclass(frozen=True)
class Series:
    """Values sampled at equal intervals, with an optional stroke color."""

    values: Sequence[float]
    color: str | None = None


def plot(c: Canvas, box: Box, series: Sequence[Series], *, progress=1., limits=None, divisions=4):
    """Draw a shared-scale line chart. Return each current tip, indexed by series."""
    values = [v for s in series for v in s.values]
    if (not series or divisions < 1 or any(len(s.values) < 2 for s in series)
            or not all(map(math.isfinite, values))):
        raise ValueError('plot requires finite series of at least two points and a positive grid count')
    lo, hi = limits if limits is not None else (min(values), max(values))
    if not math.isfinite(hi-lo) or not lo <= min(values) <= max(values) <= hi:
        raise ValueError('limits must enclose all samples')
    if lo == hi:
        lo, hi = lo - .5, hi + .5
    p, u = c.theme, clamp(progress)
    colors = (p.green, p.blue, p.gold, p.violet, p.red)
    for j in range(divisions+1):
        c.line([box.anchor(0, j/divisions), box.anchor(1, j/divisions)], p.rule, 2)
    tips = []
    for i, s in enumerate(series):
        color = s.color or colors[i % len(colors)]
        last = len(s.values)-1
        k = min(int(u*last), last-1)
        pts = [box.anchor(j/last, (hi-v)/(hi-lo)) for j, v in enumerate(s.values[:k+1])]
        v = s.values[k] + (s.values[k+1]-s.values[k]) * (u*last-k)
        tip = box.anchor(u, (hi-v)/(hi-lo))
        c.line(pts+[tip], color, 5)
        c.circle(*tip, 8, color)
        tips.append(tip)
    return tuple(tips)


def bars(c: Canvas, box: Box, values: Sequence[tuple[str, float]], *, progress=1., maximum=None,
         color=None, size=32., unit='') -> tuple[Box, ...]:
    """Draw labeled horizontal bars. Values share a nonnegative scale."""
    if not values:
        raise ValueError('expected label/value pairs')
    maximum = max(v for _, v in values) if maximum is None else maximum
    if not math.isfinite(maximum) or not all(0 <= v <= maximum for _, v in values):
        raise ValueError('bars require finite nonnegative values within the scale')
    regions = []
    for (label, value), b in zip(values, column(box, len(values))):
        u = value * clamp(progress)
        c.text(label, b.x, b.cy, size, max_width=b.w*.25)
        track = Box(b.x + b.w*.29, b.cy-b.h*.1, b.w*.48, b.h*.2)
        c.rect(track, c.theme.rule, 8)
        region = Box(track.x, track.y, track.w * u / (maximum or 1), track.h)
        c.rect(region, color or c.theme.blue, 8)
        c.text(f'{u:.1f}{unit}', b.right, b.cy, size, color or c.theme.blue, align='right',
               max_width=b.w*.2)
        regions.append(region)
    return tuple(regions)


def arc(c: Canvas, box: Box, progress=1., *, start=-90., sweep=360., width=5., color=None):
    """Trace an elliptical arc in degrees clockwise in the bounding box."""
    total = math.radians(sweep * clamp(progress))
    steps = max(2, math.ceil(abs(total)*32))
    angles = (math.radians(start) + total*i/steps for i in range(steps+1))
    path = Path(tuple(box.anchor(.5+.5*math.cos(a), .5+.5*math.sin(a)) for a in angles))
    return path.draw(c, 1. if total else 0., color or c.theme.blue, width)
