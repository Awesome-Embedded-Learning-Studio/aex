"""Logical units, typography and project-local design tokens."""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
import math
from pathlib import Path
import shutil
import subprocess

from PIL import ImageFont

Point = tuple[float, float]


def clamp(x: float) -> float:
    """Limit an interpolation parameter to the closed unit interval."""
    return min(1.0, max(0.0, x))


def mix(a: str, b: str, p: float) -> str:
    """Interpolate two #RRGGBB colors."""
    p = clamp(p)
    return '#' + ''.join(f'{round(x + (y - x) * p):02x}' for x, y in
                         zip(bytes.fromhex(a[1:]), bytes.fromhex(b[1:]), strict=True))


@dataclass(frozen=True)
class Box:
    """A rectangle in logical pixels, with origin at the top left."""

    x: float
    y: float
    w: float
    h: float

    def __post_init__(self):
        if not all(map(math.isfinite, (self.x, self.y, self.w, self.h))) or min(self.w, self.h) < 0:
            raise ValueError(f'invalid box: {self}')

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    @property
    def center(self) -> Point:
        return self.cx, self.cy

    def anchor(self, u: float = .5, v: float = .5) -> Point:
        """Locate a fractional anchor relative to the top left."""
        return self.x + self.w * u, self.y + self.h * v

    def inset(self, dx: float, dy: float | None = None) -> Box:
        """Inset opposite edges equally. Negative values expand the box."""
        dy = dx if dy is None else dy
        return Box(self.x + dx, self.y + dy, self.w - 2 * dx, self.h - 2 * dy)

    def move(self, dx: float, dy: float) -> Box:
        """Translate this box without altering its dimensions."""
        return replace(self, x=self.x + dx, y=self.y + dy)

    def intersection(self, other: Box) -> Box:
        """Return the common area, using zero extent on disjoint axes."""
        x, y = max(self.x, other.x), max(self.y, other.y)
        return Box(x, y, max(0, min(self.right, other.right) - x),
                   max(0, min(self.bottom, other.bottom) - y))

    def contains(self, other: Box, tolerance: float = 0) -> bool:
        """Test full containment with an optional per-edge tolerance."""
        return (self.x <= other.x + tolerance and self.y <= other.y + tolerance and
                self.right + tolerance >= other.right and self.bottom + tolerance >= other.bottom)


@dataclass(frozen=True)
class Theme:
    """Reusable colors and spacing. Titles and bylines belong to the project."""

    bg: str = '#0e141d'
    panel: str = '#182431'
    surface: str = '#223142'
    ink: str = '#f1f4f8'
    muted: str = '#a6b5c8'
    rule: str = '#344658'
    green: str = '#6ce5bb'
    gold: str = '#ffd071'
    red: str = '#ff826d'
    blue: str = '#90beff'
    violet: str = '#ceb0fb'
    gap: float = 24
    radius: float = 20
    pen: float = 6


@dataclass(frozen=True)
class Face:
    path: str
    index: int = 0


@lru_cache(maxsize=16)
def _face(family: str, fallback: str) -> Face:
    if shutil.which('fc-match'):
        out = subprocess.check_output(['fc-match', '-f', '%{file}:%{index}', family], text=True)
        path, _, idx = out.rpartition(':')
        if path and Path(path).is_file():
            return Face(path, int(idx or 0))
    try:
        return Face(str(ImageFont.truetype(fallback, 16).path))
    except OSError as exc:
        raise RuntimeError(f'cannot resolve {family}: supply an explicit Fonts configuration') from exc


@dataclass(frozen=True)
class Fonts:
    """Explicit face paths and collection indices for both renderers."""

    body: Face
    head: Face
    mono: Face
    bold: Face

    @classmethod
    @lru_cache(maxsize=1)
    def system(cls) -> Fonts:
        """Resolve local defaults through Fontconfig or a DejaVu fallback."""
        return cls(_face('Noto Sans CJK SC:style=Medium', 'DejaVuSans.ttf'),
                   _face('Noto Sans CJK SC:style=Bold', 'DejaVuSans-Bold.ttf'),
                   _face('Adwaita Mono', 'DejaVuSansMono.ttf'),
                   _face('Adwaita Mono:style=Bold', 'DejaVuSansMono-Bold.ttf'))

    def get(self, name: str) -> Face:
        """Resolve body, head, mono or bold to an explicit font file and face index."""
        if name not in ('body', 'head', 'mono', 'bold'):
            raise ValueError(f'unknown font role: {name}')
        return getattr(self, name)


@lru_cache(maxsize=48)
def font_at(face: Face, size: int):
    return ImageFont.truetype(face.path, size, index=face.index)


@lru_cache(maxsize=8192)
def metrics(face: Face, size: float, text: str) -> tuple[float, tuple[float, ...]]:
    """Measure before camera transforms so zoom never changes line breaks."""
    if size <= 0 or not math.isfinite(size):
        raise ValueError('font size must be positive and finite')
    n = max(1, round(size))
    font = font_at(face, n)
    return (font.getlength(text) * size / n,
            tuple(v * size / n for v in font.getbbox(text, anchor='ls')))
