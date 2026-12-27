"""Stateless camera poses for a fixed, clipped viewport."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import math
from typing import Iterator

from .canvas import Canvas
from .model import Box, Point

__all__ = ['Camera']


@dataclass(frozen=True)
class Camera:
    """Map a local point to (x + scale * u, y + scale * v) inside a viewport.

    Start with Camera(viewport) for an identity view. Each operation returns a
    new pose. Pass the current frame's progress, not a per-frame increment.
    The viewport and projected boxes are in the enclosing canvas group's units.
    """

    viewport: Box
    scale: float = 1
    x: float = 0
    y: float = 0

    def __post_init__(self):
        if not self.viewport.w or not self.viewport.h:
            raise ValueError('camera needs a positive viewport')
        if self.scale <= 0 or not all(map(math.isfinite, (self.scale, self.x, self.y))):
            raise ValueError('camera needs a positive scale and finite transform')

    def project(self, box: Box) -> Box:
        """Return the projected rectangle before clipping to the viewport."""
        return Box(self.x + self.scale * box.x, self.y + self.scale * box.y,
                   box.w * self.scale, box.h * self.scale)

    def to(self, other: Camera, p: float) -> Camera:
        """Interpolate poses, allowing spring overshoot while scale stays positive."""
        if other.viewport != self.viewport:
            raise ValueError('camera poses must share the same viewport')
        if p == 0:
            return self
        if p == 1:
            return other
        return Camera(self.viewport, self.scale + (other.scale - self.scale) * p,
                      self.x + (other.x - self.x) * p, self.y + (other.y - self.y) * p)

    def focus(self, target: Box, p: float = 1, *, padding: float = 0,
              max_zoom: float | None = None) -> Camera:
        """Fit and center a local box with a viewport-space margin and absolute zoom cap."""
        if not target.w or not target.h:
            raise ValueError('focus needs a positive target box')
        if not 0 <= 2 * padding < min(self.viewport.w, self.viewport.h):
            raise ValueError('invalid focus padding')
        inner = self.viewport.inset(padding)
        scale = min(inner.w / target.w, inner.h / target.h)
        if max_zoom is not None:
            if not math.isfinite(max_zoom) or max_zoom <= 0:
                raise ValueError('max_zoom must be positive and finite')
            scale = min(scale, max_zoom)
        return self.to(Camera(self.viewport, scale).follow(target), p)

    def pan(self, dx: float, dy: float, p: float = 1) -> Camera:
        """Move the camera in local units. Panning right moves the drawing left."""
        return Camera(self.viewport, self.scale, self.x - dx * self.scale * p,
                      self.y - dy * self.scale * p)

    def zoom(self, factor: float, p: float = 1, *, origin: Point | None = None) -> Camera:
        """Multiply magnification about a fixed local point or the viewport center."""
        if not math.isfinite(factor) or factor <= 0:
            raise ValueError('zoom factor must be positive and finite')
        u, v = self.viewport.center if origin is None else (
            self.x + self.scale * origin[0], self.y + self.scale * origin[1])
        return self.to(Camera(self.viewport, self.scale * factor,
                              u + (self.x - u) * factor, v + (self.y - v) * factor), p)

    def follow(self, target: Box | Point, p: float = 1) -> Camera:
        """Center the current frame's local target without changing magnification."""
        u, v = target.center if isinstance(target, Box) else target
        return self.to(Camera(self.viewport, self.scale, self.viewport.cx - self.scale * u,
                              self.viewport.cy - self.scale * v), p)

    def restore(self, p: float = 1) -> Camera:
        """Return toward the original untransformed view."""
        return self.to(Camera(self.viewport), p)

    @contextmanager
    def apply(self, c: Canvas, *, radius: float = 0, name: str = '') -> Iterator[Canvas]:
        """Clip in the parent space, then transform content without changing layout."""
        if not math.isfinite(radius) or radius < 0:
            raise ValueError('camera radius must be non-negative and finite')
        with c.group(clip=self.viewport, radius=radius, name=name):
            with c.group(x=self.x, y=self.y, scale=self.scale):
                yield c
