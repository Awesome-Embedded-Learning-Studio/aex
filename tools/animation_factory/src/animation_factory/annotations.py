"""Hand-drawn marks, anchor connections and progressive paths in logical units."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from math import cos, dist, hypot, pi, sin, tau
from typing import Iterable

from .canvas import Canvas
from .model import Box, Point, clamp

__all__ = ['Path', 'underline', 'arrow', 'connect', 'ring', 'bracket', 'highlight',
           'spotlight', 'shadow', 'rich_text', 'TextRun']


@dataclass(frozen=True)
class Path:
    """Piecewise linear path with arc-length sampling and partial strokes."""

    points: tuple[Point, ...]

    def __post_init__(self):
        if not self.points:
            raise ValueError('a path needs a starting point')

    @classmethod
    def cubic(cls, a: Point, b: Point, c: Point, d: Point, steps=80) -> Path:
        """Approximate a cubic Bézier curve with a configurable segment count."""
        if steps < 1:
            raise ValueError('steps must be positive')

        def at(t):
            u = 1 - t
            return tuple(u**3 * i + 3*u*u*t * j + 3*u*t*t * k + t**3 * l
                         for i, j, k, l in zip(a, b, c, d))

        return cls(tuple(at(i / steps) for i in range(steps + 1)))

    @property
    def length(self):
        return sum(dist(a, b) for a, b in pairwise(self.points))

    def prefix(self, progress: float) -> tuple[Point, ...]:
        """Return the prefix with this fraction of the total path length."""
        if progress >= 1:
            return self.points
        pts = [self.points[0]]
        remaining = clamp(progress) * self.length
        for a, b in pairwise(self.points):
            if remaining <= 0:
                break
            step = dist(a, b)
            if step > remaining:
                pts.append(tuple(x + (y-x) * remaining / step for x, y in zip(a, b)))
                break
            pts.append(b)
            remaining -= step
        return tuple(pts)

    def at(self, progress: float) -> Point:
        """Interpolate the position at a fractional arc length."""
        return self.prefix(progress)[-1]

    def draw(self, c: Canvas, progress=1., color=None, width=4., *, tag=''):
        """Stroke the visible prefix and return the current tip."""
        pts = self.prefix(progress)
        c.line(pts, color or c.theme.gold, width, tag=tag)
        return pts[-1]


def underline(c: Canvas, box: Box, progress=1., color=None, width=None):
    """Taper a pencil stroke below a selection. The curve is stable during reveal."""
    p = clamp(progress)
    width = c.theme.pen if width is None else width
    if p <= 0 or box.w == 0 or width <= 0:
        return
    upper, lower = [], []
    steps = max(3, round(box.w * p / 2))
    for i in range(steps + 1):
        u = p * i / steps
        x = box.x + u * box.w
        y = box.bottom + width * (1.22 + .39*cos(4*u+.5) + .22*sin(9*u) + .07*cos(58*u))
        r = width * (.17 + .4 * sin(pi*u)**.46)
        upper.append((x, y - r))
        lower.append((x, y + r))
    c.polygon(upper + lower[::-1], color or c.theme.gold, tag='underline')


def arrow(c: Canvas, start: Point, end: Point, progress=1., color=None, width=4., *, bend=0.):
    """Draw an arrow with a signed normal offset and a tangent-aligned tip."""
    x, y = start
    dx, dy = end[0] - x, end[1] - y
    length = hypot(dx, dy)
    if length == 0 or progress <= 0:
        return start
    ox, oy = -dy * bend / length, dx * bend / length
    curve = Path.cubic(start, (x + dx/3 + ox, y + dy/3 + oy),
                       (x + dx*2/3 + ox, y + dy*2/3 + oy), end) if bend else Path((start, end))
    pts = curve.prefix(progress)
    color = color or c.theme.gold
    c.line(pts, color, width, tag='arrow')
    a, b = pts[-1]
    prev = pts[-min(3, len(pts))]
    d = dist(prev, pts[-1])
    if d:
        head = min(width * 4.2, length * clamp(progress) * .65)
        u, v = (a - prev[0]) * head / d, (b - prev[1]) * head / d
        c.line([(a-u-v*.55, b-v+u*.55), (a, b), (a-u+v*.55, b-v-u*.55)], color, width)
    return pts[-1]


def connect(c: Canvas, source: str, target: str, progress=1., *, start=(1., .5),
            end=(0., .5), color=None, bend=0., dangling=False):
    """Link named marks in world space. A broken link requires an explicit cross."""
    if c.state.angle or c.state.scale != 1 or c.state.tx or c.state.ty:
        raise ValueError('draw world-space connections outside transformed groups')
    try:
        a, b = c.targets[source].anchor(*start), c.targets[target].anchor(*end)
    except KeyError as exc:
        raise ValueError(f'connection has no target named {exc.args[0]}') from exc
    tip = arrow(c, a, b, progress, color or (c.theme.red if dangling else c.theme.gold), bend=bend)
    if dangling and progress >= 1:
        x, y = b
        for sign in (-1, 1):
            c.line([(x-12, y-12*sign), (x+12, y+12*sign)], c.theme.red, 5, tag='dangling')
    return tip


def ring(c: Canvas, box: Box, progress=1., color=None, width=4.):
    """Trace a slightly overshooting marker ellipse around a box."""
    angles = (tau * i / 120 - 1.2 for i in range(126))
    path = Path(tuple((box.cx + (box.w * .55 + 8) * cos(a),
                       box.cy + (box.h * .6 + 9) * sin(a) + 2*cos(a*3.3)) for a in angles))
    return path.draw(c, progress, color, width, tag='ring')


def bracket(c: Canvas, box: Box, progress=1., color=None, width=4., *, right=False):
    """Group several rows with a margin bracket."""
    x = box.right + 18 if right else box.x - 18
    dx = -12 if right else 12
    path = Path(((x+dx, box.y), (x, box.y), (x, box.bottom), (x+dx, box.bottom)))
    path.draw(c, progress, color, width)


def highlight(c: Canvas, box: Box, progress=1., color=None, *, opacity=.22):
    """Sweep translucent ink over a selection."""
    with c.group(opacity=opacity):
        c.rect(Box(box.x, box.y, box.w * clamp(progress), box.h), color or c.theme.gold, 5)


def spotlight(c: Canvas, box: Box, opacity=.7, *, color='#000000'):
    """Dim the logical frame except for the specified rectangle."""
    b = Box(0, 0, c.width, c.height).intersection(box)
    with c.group(opacity=opacity):
        if not b.w or not b.h:
            c.rect(Box(0, 0, c.width, c.height), color)
            return
        for area in (Box(0, 0, c.width, b.y), Box(0, b.bottom, c.width, c.height-b.bottom),
                     Box(0, b.y, b.x, b.h), Box(b.right, b.y, c.width-b.right, b.h)):
            c.rect(area, color)


def shadow(c: Canvas, box: Box, *, radius=16., spread=12., opacity=.24, offset=(0, 8)):
    """Layer soft edges below a panel. Draw the opaque panel afterwards."""
    if spread < 0:
        raise ValueError('spread cannot be negative')
    with c.group(opacity=1 - (1 - clamp(opacity))**(1/6)):
        for i in range(6):
            d = spread * i / 5
            c.rect(box.move(*offset).inset(-d), '#000000', radius + d)


@dataclass(frozen=True)
class TextRun:
    text: str
    color: str | None = None
    font: str = 'body'


def rich_text(c: Canvas, runs: Iterable[TextRun], x, y, size=38., *, align='left') -> list[Box]:
    """Place consecutive styled runs and return their individual selection boxes."""
    runs = tuple(runs)
    length = sum(c.measure(r.text, size, r.font) for r in runs)
    x -= length * {'left': 0, 'center': .5, 'right': 1}[align]
    boxes = []
    for r in runs:
        b = c.text(r.text, x, y, size, r.color, font=r.font)
        boxes.append(b)
        x = b.right
    return boxes
