"""Render a logical display list to an opaque RGB frame on the CPU."""

from __future__ import annotations

from dataclasses import replace
from typing import Iterator

from PIL import Image

from .canvas import Canvas, Draw
from .model import Box


def _commands(canvas: Canvas, size: tuple[int, int]) -> Iterator[Draw]:
    """Map the camera and world-space clips to pixels without changing the scene."""
    width, height = size
    scale = min(width / canvas.width, height / canvas.height)
    dx = (width - canvas.width * scale) / 2
    dy = (height - canvas.height * scale) / 2
    # Content outside the logical canvas must not spill into the letterbox.
    frame = ((Box(dx, dy, canvas.width * scale, canvas.height * scale), 0.),) if dx or dy else ()
    for op in sorted(canvas.ops, key=lambda item: item.state.z):
        if scale == 1 and not frame:
            yield op
            continue
        s = op.state
        clips = tuple((Box(dx + b.x * scale, dy + b.y * scale, b.w * scale, b.h * scale),
                       radius * scale) for b, radius in s.clips)
        yield replace(op, state=replace(s, tx=dx + s.tx * scale, ty=dy + s.ty * scale,
                                        scale=s.scale * scale, clips=frame + clips))


def rasterize(canvas: Canvas, backend: str = 'pillow',
              size: tuple[int, int] | None = None) -> Image.Image:
    """Fit the canvas into size, centering it on the canvas background."""
    logical = canvas.width, canvas.height
    if size is None:
        size = logical
    if len(size) != 2 or any(type(n) is not int or n <= 0 for n in (*logical, *size)):
        raise ValueError('canvas and output sizes must be pairs of positive integers')
    if backend == 'pillow':
        from ._pillow import render
    elif backend == 'skia':
        try:
            from ._skia import render
        except ImportError as exc:
            raise RuntimeError('the skia backend requires skia-python') from exc
    else:
        raise ValueError(f'unknown raster backend: {backend}')
    return render(size, canvas.background, _commands(canvas, size))
