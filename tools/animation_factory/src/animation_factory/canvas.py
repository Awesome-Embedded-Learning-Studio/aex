"""A backend-neutral display list. Coordinates remain logical until rasterization."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field, replace
import math
from typing import Callable, Iterable, Mapping

from PIL import Image

from .model import Box, Fonts, Point, Theme, clamp, metrics


@dataclass(frozen=True)
class State:
    # Translation in world coordinates, uniform scaling and clockwise degrees.
    tx: float = 0
    ty: float = 0
    scale: float = 1
    angle: float = 0
    opacity: float = 1
    # Axis-aligned rounded clips in WORLD coordinates, including parent clips.
    clips: tuple[tuple[Box, float], ...] = ()
    z: int = 0
    name: str = ''

    def point(self, x: float, y: float) -> Point:
        a = math.radians(self.angle)
        c, s = math.cos(a) * self.scale, math.sin(a) * self.scale
        return self.tx + c * x - s * y, self.ty + s * x + c * y

    def bounds(self, b: Box) -> Box:
        xs, ys = zip(*(self.point(x, y) for x in (b.x, b.right) for y in (b.y, b.bottom)))
        return Box(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


@dataclass(frozen=True)
class Draw:
    kind: str
    args: tuple
    fill: str | None
    stroke: str | None
    width: float
    state: State
    tag: str


class Canvas:
    """A single instant of a scene. Text y is the optical middle, not the top."""

    def __init__(self, t=0.0, *, width=1920, height=1080, theme=None, fonts=None, cues=None):
        self.t, self.width, self.height = t, width, height
        self.theme = theme or Theme()
        self.background = self.theme.bg
        self.fonts = fonts or Fonts.system()
        self.cues = dict(cues or {})
        self.state = State()
        self.ops: list[Draw] = []
        self.targets: dict[str, Box] = {}
        self.target_states: dict[str, State] = {}

    def at(self, when: float | str) -> float:
        """Seconds since a named or numeric cue, negative before the cue."""
        cue = self.cues[when] if isinstance(when, str) else when
        return round(round(self.t, 9) - round(cue, 9), 9)

    def progress(self, when: float | str, duration: float = .6, ease=None) -> float:
        """Map elapsed time to [0, 1] before applying the optional easing curve."""
        duration = round(duration, 9)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError('duration must be positive and finite')
        u = clamp(self.at(when) / duration)
        return ease(u) if ease else u * u * (3 - 2 * u)

    @contextmanager
    def group(self, *, x=0., y=0., scale=1., angle=0., origin=(0., 0.), opacity=1.,
              clip: Box | None = None, radius=0., z=0, name='', theme=None):
        """Transform around origin, then translate. Clips are local and unrotated."""
        old, old_theme = self.state, self.theme
        if not all(map(math.isfinite, (x, y, scale, angle, opacity, *origin))) or scale <= 0:
            raise ValueError('invalid transform or opacity')
        px, py = old.point(x + origin[0], y + origin[1])
        s = State(0, 0, old.scale * scale, old.angle + angle, old.opacity * clamp(opacity),
                  old.clips, old.z + z, '/'.join(filter(None, (old.name, name))))
        ax, ay = s.point(*origin)
        s = replace(s, tx=px - ax, ty=py - ay)
        if clip is not None:
            if s.angle % 360:
                raise ValueError('use an unrotated clipping group around the rotated content')
            s = replace(s, clips=s.clips + ((s.bounds(clip), radius * s.scale),))
        self.state, self.theme = s, theme or old_theme
        try:
            yield self
        finally:
            self.state, self.theme = old, old_theme

    def mark(self, name: str, box: Box) -> Box:
        """Expose a world-space anchor for connections or independent checks."""
        if name in self.targets:
            raise ValueError(f'duplicate target: {name}')
        self.targets[name] = self.state.bounds(box)
        self.target_states[name] = self.state
        return box

    def _add(self, kind, args, fill=None, stroke=None, width=0, tag=''):
        if self.state.opacity > 0:
            self.ops.append(Draw(kind, args, fill, stroke, width, self.state, tag))

    def rect(self, box: Box, fill=None, radius=0., *, stroke=None, width=2., tag=''):
        """Fill or outline a rounded box, returning its original bounds."""
        if box.w and box.h:
            self._add('rect', (box, min(max(radius, 0), box.w / 2, box.h / 2)), fill, stroke, width, tag)
        return box

    def gradient(self, box: Box, start: str, end: str, *, vertical=True, radius=0., tag=''):
        """Fill a rounded box with a vertical or horizontal linear gradient."""
        self._add('gradient', (box, start, end, vertical, radius), tag=tag)

    def circle(self, x, y, radius, fill=None, *, stroke=None, width=2., tag=''):
        """Place a circle at a local center with optional outline."""
        if radius > 0:
            self._add('circle', (x, y, radius), fill, stroke, width, tag)

    def line(self, points: Iterable[Point], color, width=3., *, tag=''):
        """Stroke an open polyline with round caps."""
        pts = tuple(points)
        if len(pts) >= 2 and width > 0:
            self._add('line', (pts,), stroke=color, width=width, tag=tag)

    def polygon(self, points: Iterable[Point], fill, *, tag=''):
        """Close and fill a path with at least three vertices."""
        pts = tuple(points)
        if len(pts) >= 3:
            self._add('polygon', (pts,), fill=fill, tag=tag)

    def image(self, image: Image.Image, box: Box, *, tag=''):
        """Stretch a Pillow image into the given box, preserving source alpha."""
        self._add('image', (image, box), tag=tag)

    def measure(self, text: str, size: float, font='body') -> float:
        """Return text advance before camera transforms, in logical pixels."""
        return metrics(self.fonts.get(font), size, text)[0]

    def text(self, text: str, x: float, y: float, size=38., color=None, *, font='body',
             align='left', max_width=None, tag='') -> Box:
        """Return the logical advance box, independent of camera and output size."""
        if '\n' in text:
            raise ValueError('text() expects a single line')
        face = self.fonts.get(font)
        length = self.measure(text, size, font)
        if max_width is not None and length > max_width:
            size *= max_width / length
            length = self.measure(text, size, font)
            if length > max_width:
                size *= max_width / length
                length = self.measure(text, size, font)
        left = x - length * {'left': 0, 'center': .5, 'right': 1}[align]
        baseline = y + size * (.365 if font in ('body', 'head') else .328)
        if text.strip():
            self._add('text', (text, left, baseline, size, face), fill=color or self.theme.ink, tag=tag)
        return Box(left, y - size / 2, length, size)


@dataclass(frozen=True)
class Scene:
    """Pure draw callback evaluated at any local second, with no playback state."""

    name: str
    duration: float
    draw: Callable[[Canvas], None]
    cues: Mapping[str, float] = field(default_factory=dict)
    theme: Theme = field(default_factory=Theme)
    fonts: Fonts = field(default_factory=Fonts.system)
    width: int = 1920
    height: int = 1080

    def __post_init__(self):
        if not self.name or not math.isfinite(self.duration) or self.duration <= 0:
            raise ValueError('scene requires a name and positive finite duration')
        if min(self.width, self.height) <= 0 or any(not 0 <= v <= self.duration for v in self.cues.values()):
            raise ValueError(f'{self.name}: invalid dimensions or cue outside scene')

    def frame(self, t: float) -> Canvas:
        """Evaluate at local second t, including the optional endpoint pose."""
        if not 0 <= t <= self.duration:
            raise ValueError(f'{self.name}: {t} outside [0,{self.duration}]')
        c = Canvas(t, width=self.width, height=self.height, cues=self.cues, theme=self.theme, fonts=self.fonts)
        self.draw(c)
        c.ops.sort(key=lambda op: op.state.z)
        return c
