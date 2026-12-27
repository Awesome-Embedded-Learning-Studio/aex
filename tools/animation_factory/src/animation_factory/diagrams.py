"""Composable engineering diagrams with stable anchors and normalized progress.

The functions return local geometry even for a partly revealed diagram. Passing
``name`` also registers world-space marks as ``name.index`` or ``name.node``.
Indices start at zero. A single lifetime registers its own name directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot
from typing import Mapping, Sequence

from .annotations import arrow
from .canvas import Canvas
from .layout import align, column, fr, row
from .model import Box, Point, clamp, mix

__all__ = ['MemoryBlock', 'memory_blocks', 'memory_stack', 'pointer', 'FlowNode',
           'FlowEdge', 'flowchart', 'timeline', 'lifetime', 'swimlanes']


def _mark(c, name, boxes):
    if name:
        for i, box in enumerate(boxes):
            c.mark(f'{name}.{i}', box)
    return boxes


@dataclass(frozen=True)
class MemoryBlock:
    """One weighted storage region. Color may change independently of allocation size."""

    label: str = ''
    color: str | None = None
    weight: float = 1.


def _storage(c, box, blocks, split, gap, size, font, progress, name):
    blocks = [MemoryBlock(b) if isinstance(b, str) else b for b in blocks]
    cells = split(box, [fr(b.weight) for b in blocks], gap=gap)
    for i, (cell, block) in enumerate(zip(cells, blocks, strict=True)):
        color = block.color or c.theme.rule
        with c.group(opacity=progress * len(cells) - i):
            c.rect(cell, mix(c.theme.panel, color, .14), c.theme.radius / 2,
                   stroke=color, width=2, tag='memory')
            if block.label:
                c.text(block.label, *cell.center, min(size, cell.h * .62),
                       block.color or c.theme.ink, font=font, align='center', max_width=.88 * cell.w)
    return _mark(c, name, cells)


def memory_blocks(c: Canvas, box: Box, blocks: Sequence[MemoryBlock | str], *,
                  gap=6., size=32., font='mono', progress=1., name='') -> tuple[Box, ...]:
    """Lay out a strip of cells, revealing them from left to right."""
    return _storage(c, box, blocks, row, gap, size, font, progress, name)


def memory_stack(c: Canvas, box: Box, frames: Sequence[MemoryBlock | str], *,
                 gap=6., size=32., font='mono', progress=1., name='') -> tuple[Box, ...]:
    """Lay out a stack in display order, top frame first."""
    return _storage(c, box, frames, column, gap, size, font, progress, name)


def _ports(source: Point | Box, target: Point | Box) -> tuple[Point, Point]:
    a = source if isinstance(source, Box) else Box(*source, 0, 0)
    b = target if isinstance(target, Box) else Box(*target, 0, 0)
    dx, dy = b.cx - a.cx, b.cy - a.cy
    if abs(dx) - (a.w + b.w) / 2 >= abs(dy) - (a.h + b.h) / 2:
        return a.anchor(float(dx >= 0), .5), b.anchor(float(dx < 0), .5)
    return a.anchor(.5, float(dy >= 0)), b.anchor(.5, float(dy < 0))


def pointer(c: Canvas, source: Box | Point, target: Box | Point, progress=1.,
            color=None, width=4., *, bend=0.) -> Point:
    """Connect local points or facing box sides. Return the moving tip for a payload."""
    start, end = _ports(source, target)
    color = color or c.theme.gold
    c.circle(*start, width * 1.7 * clamp(progress * 5), color, tag='pointer')
    return arrow(c, start, end, progress, color, width, bend=bend)


@dataclass(frozen=True)
class FlowNode:
    """A process box, rounded state or diamond decision in a caller-supplied layout."""

    box: Box
    label: str
    color: str | None = None
    shape: str = 'box'
    progress: float = 1.
    detail: str = ''
    font: str = 'head'
    detail_font: str = 'body'


@dataclass(frozen=True)
class FlowEdge:
    """Directed link. Optional start/end ports are fractional anchors on the nodes."""

    source: str
    target: str
    color: str | None = None
    progress: float = 1.
    bend: float = 0.
    label: str = ''
    start: Point | None = None
    end: Point | None = None


def _node(c, node, size):
    b, color = node.box, node.color or c.theme.blue
    fill = mix(c.theme.panel, color, .12)
    if node.shape == 'decision':
        corners = [(b.x, b.cy), (b.cx, b.y), (b.right, b.cy), (b.cx, b.bottom)]
        c.polygon(corners, fill, tag='decision')
        c.line(corners + [corners[0]], color, 3)
        b = align(b, b.w * .55, b.h * .45)
    elif node.shape in ('state', 'box'):
        radius = b.h / 2 if node.shape == 'state' else c.theme.radius
        c.rect(b, fill, radius, stroke=color, width=3, tag=node.shape)
        b = b.inset(.1 * b.w, .1 * b.h)
    else:
        raise ValueError(f'invalid node shape: {node.shape}')
    size = min(size, b.h / (2.1 if node.detail else 1))
    c.text(node.label, b.cx, b.cy - (.5 * size if node.detail else 0), size,
           color, font=node.font, align='center', max_width=b.w)
    if node.detail:
        c.text(node.detail, b.cx, b.cy + .68 * size, .74 * size, c.theme.ink,
               font=node.detail_font, align='center', max_width=b.w)


def _edge(c, edge, boxes, size):
    a, b = boxes[edge.source], boxes[edge.target]
    start, end = _ports(a, b)
    bend = edge.bend
    if edge.source == edge.target:
        bend = bend or -a.h
        side = 1 if bend > 0 else 0
        start, end = a.anchor(.32, side), a.anchor(.68, side)
    if edge.start is not None:
        start = a.anchor(*edge.start)
    if edge.end is not None:
        end = b.anchor(*edge.end)
    color = edge.color or c.theme.muted
    arrow(c, start, end, edge.progress, color, bend=bend)
    if edge.label:
        dx, dy = end[0] - start[0], end[1] - start[1]
        offset = .75 * bend / (hypot(dx, dy) or 1)
        x, y = start[0] + dx / 2 - dy * offset, start[1] + dy / 2 + dx * offset
        with c.group(opacity=(edge.progress - .5) * 4):
            w = c.measure(edge.label, size) + size * .7
            c.rect(Box(x - w / 2, y - size * .7, w, size * 1.4), c.theme.bg, size / 2)
            c.text(edge.label, x, y, size, color, align='center')


def flowchart(c: Canvas, nodes: Mapping[str, FlowNode], edges: Sequence[FlowEdge] = (),
              *, size=36., name='') -> dict[str, Box]:
    """Draw edges behind nodes. Each node and edge has its own reveal progress."""
    boxes = {key: node.box for key, node in nodes.items()}
    for edge in edges:
        if edge.source not in nodes or edge.target not in nodes:
            raise ValueError(f'unknown node in edge: {edge.source} -> {edge.target}')
        _edge(c, edge, boxes, size * .72)
    for key, node in nodes.items():
        if name:
            c.mark(f'{name}.{key}', node.box)
        with c.group(opacity=node.progress):
            _node(c, node, size)
    return boxes


def timeline(c: Canvas, box: Box, events: Sequence[tuple[float, str]], *, progress=1.,
             color=None, size=30., name='') -> tuple[Box, ...]:
    """Draw ordered (fraction, label) milestones and return their dot boxes."""
    times = [t for t, _ in events]
    if any(not 0 <= t <= 1 for t in times) or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError('milestones must increase strictly within [0, 1]')
    color = color or c.theme.green
    radius = min(box.h * .12, size * .28, box.w / 4)
    y = box.bottom - radius
    start, width = box.x + radius, box.w - 2 * radius
    c.line([(start, y), (start + width, y)], c.theme.rule, 4)
    if progress > 0:
        c.line([(start, y), (start + width * clamp(progress), y)], color, 4)
    xs = [start + width * t for t in times]
    dots = []
    for i, (t, label) in enumerate(events):
        x = xs[i]
        left = (xs[i-1] + x) / 2 if i else box.x
        right = (xs[i+1] + x) / 2 if i + 1 < len(xs) else box.right
        ink = color if progress >= t else c.theme.muted
        c.circle(x, y, radius, ink, tag='milestone')
        dots.append(Box(x - radius, y - radius, 2 * radius, 2 * radius))
        if label:
            font_size = min(size, .58 * box.h)
            limit = .9 * (right - left)
            half = min(c.measure(label, font_size), limit) / 2
            cx = min(max(x, left + half), right - half)
            c.text(label, cx, box.y + box.h * .32, font_size, ink, align='center', max_width=limit)
    return _mark(c, name, dots)


def lifetime(c: Canvas, box: Box, start=0., end=1., *, progress=1., color=None,
             label='', size=30., font='body', name='') -> Box:
    """Show an object's active interval on a lane. Progress uses the lane's time scale."""
    if not 0 <= start < end <= 1:
        raise ValueError('lifetime requires 0 <= start < end <= 1')
    span = Box(box.x + start * box.w, box.y, box.w * (end - start), box.h)
    if name:
        c.mark(name, span)
    p = clamp((progress - start) / (end - start))
    color = color or c.theme.green
    if p:
        c.rect(Box(span.x, span.y, span.w * p, span.h), mix(c.theme.panel, color, .22),
               c.theme.radius / 3, tag='lifetime')
        c.line([span.anchor(0, 0), span.anchor(0, 1)], color, 4)
        if p >= 1:
            c.line([span.anchor(1, 0), span.anchor(1, 1)], color, 4)
        if label:
            with c.group(opacity=20 * p - 19):
                c.text(label, *span.center, min(size, span.h * .7), color, font=font,
                       align='center', max_width=.9 * span.w)
    return span


def swimlanes(c: Canvas, box: Box, labels: Sequence[str], *, gap=16., size=30.,
              label_width=None, progress=1., color=None, name='') -> tuple[Box, ...]:
    """Return equal-width time tracks for lifetimes and cross-lane messages."""
    items = column(box, len(labels), gap=gap)
    if label_width is None:
        label_width = min(box.w * .35, max(c.measure(s, size) for s in labels) + size)
    tracks = []
    for area, label in zip(items, labels, strict=True):
        title, track = row(area, [label_width, fr()])
        c.rect(area, c.theme.panel, c.theme.radius / 2, tag='lane')
        c.text(label, *title.center, min(size, title.h * .72), align='center', max_width=title.w * .9)
        c.line([track.anchor(0), track.anchor(1)], c.theme.rule, 3)
        if progress > 0:
            c.line([track.anchor(0), track.anchor(clamp(progress))], color or c.theme.blue, 3)
        tracks.append(track)
    return _mark(c, name, tuple(tracks))
