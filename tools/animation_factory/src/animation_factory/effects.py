"""Seekable visual actions. Pass progress from Canvas.progress or a Schedule.

All drawing uses local coordinates. A route resolves named marks on the current
frame, so both the pen and a travelling marker can follow moving components.
"""

from __future__ import annotations

import math

from .annotations import Path, highlight, underline
from .canvas import Canvas
from .model import Box, Point, mix
from .motion import interpolate, linear

__all__ = ['morph_box', 'move_focus', 'route', 'trace', 'packet', 'ripple', 'rolling_number']


def _positive(value, name):
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be positive and finite')


def _normal(a, b, bend):
    if not all(math.isfinite(v) for v in (*a, *b, bend)):
        raise ValueError('expected finite coordinates and bend')
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    return (-dy * bend / length, dx * bend / length) if length else (0., 0.)


def morph_box(before: Box, after: Box, progress: float, *, bend=0.) -> Box:
    """Move and resize a box, offsetting its midpoint by bend pixels to the right of travel."""
    u = linear(progress)
    dx, dy = _normal(before.center, after.center, bend)
    if u in (0., 1.):
        return after if u else before
    return interpolate(before, after, u).move(4*u*(1-u)*dx, 4*u*(1-u)*dy)


def move_focus(c: Canvas, before: Box, after: Box, progress: float, *, color=None,
               bend=0., opacity=.18, pen=None, mark='') -> Box:
    """Slide a selection between measured spans. Draw before text and optionally register it."""
    current = morph_box(before, after, progress, bend=bend)
    highlight(c, current, color=color, opacity=opacity)
    underline(c, current, color=color, width=pen)
    if mark:
        c.mark(mark, current)
    return current


def _anchor(c, target, uv):
    if isinstance(target, Box):
        return target.anchor(*uv)
    if isinstance(target, str):
        if target not in c.targets:
            raise ValueError(f'unknown route anchor {target!r}, mark it before routing')
        # Canvas marks are world-space AABBs. Invert the current group exactly
        # once, including any translation around a scaled or rotated origin.
        x, y = c.targets[target].anchor(*uv)
        s = c.state
        x, y = (x - s.tx) / s.scale, (y - s.ty) / s.scale
        a = math.radians(s.angle)
        return x*math.cos(a) + y*math.sin(a), y*math.cos(a) - x*math.sin(a)
    if isinstance(target, tuple) and len(target) == 2:
        return target
    raise TypeError('route endpoint must be a Box, a mark name or an (x, y) tuple')


def route(c: Canvas, source: Box | str | Point, target: Box | str | Point, *,
          start=(1., .5), end=(0., .5), bend=0.) -> Path:
    """Connect boxes, marks or points. Recompute in the drawing group on every frame."""
    a, b = _anchor(c, source, start), _anchor(c, target, end)
    ox, oy = _normal(a, b, bend)
    if not bend or a == b:
        return Path((a, b))
    dx, dy = (b[0]-a[0])/3, (b[1]-a[1])/3
    # Both control points offset by 4/3 produce the requested midpoint offset.
    return Path.cubic(a, (a[0]+dx+ox*4/3, a[1]+dy+oy*4/3),
                      (b[0]-dx+ox*4/3, b[1]-dy+oy*4/3), b)


def trace(c: Canvas, path: Path, progress=1., *, release=0., color=None, width=4.,
          head=True) -> Point:
    """Grow a line and retract its tip along the same curve. Return the visible tip."""
    _positive(width, 'width')
    amount = linear(progress) * (1 - linear(release))
    pts = path.prefix(amount)
    tip = pts[-1]
    length = path.length
    if not amount or not length:
        return tip
    prev = next((p for p in reversed(pts) if p != tip), None)
    if prev is None:
        return tip
    ink = color or c.theme.blue
    c.line(pts, ink, width, tag='trace')
    if head:
        size = min(width*4, length*amount*.6) / math.dist(prev, tip)
        x, y = tip
        a, b = (x-prev[0])*size, (y-prev[1])*size
        c.line([(x-a-.54*b, y-b+.54*a), tip, (x-a+.54*b, y-b-.54*a)],
               ink, width, tag='trace.head')
    return tip


def packet(c: Canvas, path: Path, progress: float, *, color=None, radius=9.,
           tail=.14, reverse=False) -> Point:
    """Send a fading marker along a path. No persistent dots before or after transit."""
    _positive(radius, 'radius')
    u, tail = linear(progress), linear(tail)
    point = path.at(1-u if reverse else u)
    if not 0 < u < 1 or not path.length:
        return point
    ink = color or c.theme.blue
    with c.group(opacity=min(1., 12*u, 12*(1-u))):
        if tail:
            for i in range(6, 0, -1):
                t = u - tail*i/6
                if t >= 0:
                    with c.group(opacity=1-i/7):
                        c.circle(*path.at(1-t if reverse else t), radius*(1-i/8), ink, tag='packet.tail')
        with c.group(opacity=.22):
            c.circle(*point, radius*2.2, ink, tag='packet.halo')
        c.circle(*point, radius, ink, tag='packet')
        c.circle(*point, radius*.5, c.theme.ink, tag='packet.core')
    return point


def ripple(c: Canvas, point: Point, progress: float, *, color=None, radius=50., width=4.):
    """Emit a single expanding ring from an arrival, click or invalidation point."""
    _positive(radius, 'radius')
    _positive(width, 'width')
    u = linear(progress)
    if 0 < u < 1:
        with c.group(opacity=1-u):
            c.circle(*point, radius*u*(2-u), stroke=color or c.theme.gold, width=width, tag='ripple')


def rolling_number(c: Canvas, box: Box, old: int, new: int, progress: float, *,
                   color=None, previous_color=None, size=52., font='bold') -> Box:
    """Roll two integer labels in a clipped slot. Both use the same fitted size."""
    if type(old) is not int or type(new) is not int:
        raise ValueError('rolling_number needs integer states')
    _positive(min(box.w, box.h), 'counter dimensions')
    _positive(size, 'size')
    u = linear(progress)
    longest = max(c.measure(str(n), size, font) for n in (old, new))
    n = min(size, box.h*.72, size*box.w*.92/max(longest, .001))
    ink = color or c.theme.ink
    tone = mix(previous_color, ink, u) if previous_color else ink
    direction = 1 if new > old else -1
    labels = [(old, -u), (new, 1-u)] if old != new else [(new, 0.)]
    with c.group(clip=box):
        for value, offset in labels:
            if abs(offset) < 1:
                c.text(str(value), box.cx, box.cy+offset*box.h*direction, n, tone,
                       font=font, align='center', tag='crop' if offset else 'counter')
    return box
