"""Stateless UI drawings and recipes. All defaults follow the current canvas theme.

Use ``c.group(theme=replace(c.theme, ...))`` for a whole subtree, or pass a
local accent. Geometry returned by a widget is local to its caller. Named
anchors use world coordinates, like ``Canvas.mark``.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, cos, floor, isfinite, sin, tau
from typing import Callable, Sequence

from .canvas import Canvas
from .model import Box, Point, clamp, mix

__all__ = ['card', 'window', 'button', 'input_field', 'pointer', 'notification',
           'progress_bar', 'list_view', 'spinner', 'ActionRow', 'ProgressDialog']


def card(c: Canvas, box: Box, *, fill=None, stroke=None, radius=None, width=2.) -> Box:
    """Draw a panel. Pass width=0 to omit the border."""
    p = c.theme
    return c.rect(box, fill or p.panel, p.radius if radius is None else radius,
                  stroke=(stroke or p.rule) if width else None, width=width, tag='card')


def window(c: Canvas, box: Box, title: str, *, accent=None, close_hover=0.,
           title_size=32., bar_height=76., name='') -> Box:
    """Draw a frame and return its unpadded body. Marks: name, .close and .body."""
    h = bar_height
    if not 0 < h < box.h or box.w <= 3 * h:
        raise ValueError('window needs height > bar_height and width > 3 * bar_height')
    p = c.theme
    y = box.y + .5 * h
    x = box.right - .62 * h
    close = Box(x - .34*h, y - .34*h, .68*h, .68*h)
    body = Box(box.x, box.y + h, box.w, box.h - h)
    if name:
        c.mark(name, box)
        c.mark(name + '.close', close)
        c.mark(name + '.body', body)
    card(c, box)
    for i, color in enumerate((accent or p.green, p.muted, p.rule)):
        c.circle(box.x + h * (.42 + .32*i), y, .08*h, color)
    c.text(title, box.cx, y, min(title_size, .6*h), font='head', align='center',
           max_width=box.w - 2.6*h, tag='window.title')
    if close_hover > 0:
        c.rect(close, mix(p.panel, p.red, close_hover), p.radius * .44, tag='window.hover')
    d = h * .13
    for sign in (-1, 1):
        c.line([(x-d, y-sign*d), (x+d, y+sign*d)], mix(p.muted, p.bg, close_hover),
               .05*h, tag='window.close')
    c.line([(box.x + 1, body.y), (box.right - 1, body.y)], p.rule, 2)
    return body


def button(c: Canvas, box: Box, label: str, *, accent=None, press=0., hover=0.,
           size=34., font='head', color=None) -> Box:
    """Draw a labeled action with independent hover and press amounts in [0, 1]."""
    p = c.theme
    fill = mix(accent or p.green, p.ink, .22 * clamp(hover))
    with c.group(scale=1 - .055 * clamp(press), origin=box.center):
        c.rect(box, mix(fill, p.bg, .2 * clamp(press)), p.radius * .65, tag='button')
        c.text(label, *box.center, min(size, box.h * .64), color or p.bg,
               font=font, align='center', max_width=box.w * .84, tag='button.label')
    return box


def input_field(c: Canvas, box: Box, value='', *, placeholder='', focus=0., caret=None,
                accent=None, size=34., font='body') -> Box:
    """Draw one fitted line and return its text box. Override caret opacity to stop blinking."""
    p = c.theme
    accent = accent or p.green
    focus = clamp(focus)
    c.rect(box, p.bg, p.radius * .65, stroke=mix(p.rule, accent, focus),
           width=2 + 2*focus, tag='input')
    pad = min(p.gap, .14*box.w)
    x = box.x + pad
    size = min(size, .6*box.h)
    text = c.text(value or placeholder, x, box.cy, size, p.ink if value else p.muted,
                  font=font if value else 'body', max_width=box.w - 2.5*pad, tag='input.value')
    if caret is None:
        caret = clamp(1.5 + 2*cos(tau*c.t))
    if focus and caret > 0:
        pos = text.right + pad*.22 if value else x - pad*.34
        height = 1.15 * (text.h if value else size)
        with c.group(opacity=focus*clamp(caret)):
            c.rect(Box(pos, box.cy - height/2, min(4, pad*.17), height), accent, 2, tag='caret')
    return text


def pointer(c: Canvas, point: Point, *, size=50., click=0., color=None) -> None:
    """Position the tip of a mouse cursor. Animate click from 0 to 1 for a ripple."""
    if not isfinite(size) or size <= 0:
        raise ValueError('pointer size must be positive and finite')
    p = c.theme
    if 0 < click < 1:
        with c.group(opacity=1-click):
            c.circle(*point, size*(.24 + .76*click), stroke=p.gold, width=4, tag='click')
    with c.group(x=point[0], y=point[1], scale=size/50):
        points = [(0, 0), (5, 44), (15, 33), (24, 50), (33, 45), (23, 28), (39, 27)]
        c.line(points + [points[0]], p.bg, 6)
        c.polygon(points, color or p.ink, tag='pointer')


def notification(c: Canvas, box: Box, title: str, detail='', *, accent=None,
                 size=34., font='head', detail_font='body') -> Box:
    """Draw an accent stripe and a message with an optional second line."""
    p = c.theme
    accent = accent or p.gold
    card(c, box, fill=mix(p.panel, accent, .08), stroke=mix(p.rule, accent, .45))
    pad = min(p.gap, .1*box.w)
    c.rect(Box(box.x + .75*pad, box.y + .21*box.h, .25*pad, .58*box.h), accent, .15*pad)
    x = box.x + 1.75*pad
    limit = box.right - x - pad
    size = min(size, box.h * (.37 if detail else .62))
    c.text(title, x, box.cy - (.58 * size if detail else 0), size, accent, font=font,
           max_width=limit, tag='notification.title')
    if detail:
        c.text(detail, x, box.cy + .67*size, size*.84, p.ink, font=detail_font,
               max_width=limit, tag='notification.detail')
    return box


def _fraction(value):
    if not isfinite(value):
        raise ValueError('progress must be finite')
    return clamp(value)


def progress_bar(c: Canvas, box: Box, value: float, *, accent=None, track=None) -> Box:
    """Draw a fractional bar, returning the filled part, including an empty box at zero."""
    filled = Box(box.x, box.y, box.w * _fraction(value), box.h)
    c.rect(box, track or c.theme.rule, box.h/2, tag='progress.track')
    return c.rect(filled, accent or c.theme.green, box.h/2, tag='progress.fill')


def spinner(c: Canvas, point: Point, *, radius=20., accent=None, phase=None) -> None:
    """Draw a rotating trail. Phase is measured in turns and defaults to canvas time."""
    phase = c.t * .85 if phase is None else phase
    if not isfinite(radius) or radius <= 0 or not isfinite(phase):
        raise ValueError('spinner needs a positive finite radius and finite phase')
    x, y = point
    for i in range(12):
        a = tau * (phase - i/12)
        with c.group(opacity=1 - .072*i):
            c.circle(x + radius*cos(a), y + radius*sin(a), radius*.19,
                     accent or c.theme.green, tag='spinner')


def list_view(c: Canvas, box: Box, items: Sequence[str], *, row_height=70., scroll=0.,
              draw_row: Callable[[Canvas, Box, int, str], None] | None = None,
              size=32., font='body', scrollbar=True) -> None:
    """Scroll by fractional rows. Only visible items call draw_row(canvas, box, index, item).

    The viewport clips rows. In custom rows tag intentionally cropped text as
    ``crop`` so that geometry checks can distinguish it from unintended overflow.
    """
    if row_height <= 0 or not isfinite(row_height) or not isfinite(scroll):
        raise ValueError('list_view needs a positive finite row height and finite scroll')
    if not items or not box.w or not box.h:
        return
    visible = box.h / row_height
    extent = max(0., len(items) - visible)
    offset = min(extent, max(0., scroll))
    gutter = min(c.theme.gap, box.w*.1) if extent and scrollbar else 0
    with c.group(clip=box):
        for i in range(floor(offset), min(len(items), ceil(offset + visible))):
            row = Box(box.x, box.y + row_height * (i-offset), box.w - gutter, row_height)
            if draw_row is not None:
                draw_row(c, row, i, items[i])
            else:
                # Leave space for glyphs whose ink starts left of the pen.
                pad = min(.08*row.w, size*.35)
                c.text(items[i], row.x + pad, row.cy, min(size, .64*row_height),
                       font=font, max_width=row.w - 2*pad, tag='crop' if not box.contains(row) else '')
    if gutter:
        x, width = box.right - gutter*.32, gutter*.32
        h = box.h * visible / len(items)
        y = box.y + (box.h-h)*offset/extent
        c.rect(Box(x, box.y, width, box.h), c.theme.rule, width/2)
        c.rect(Box(x, y, width, h), c.theme.muted, width/2, tag='scroll.thumb')


@dataclass(frozen=True)
class ActionRow:
    """Pair an editable field with an action. Either painter can be replaced independently."""

    field: Callable = input_field
    action: Callable = button

    def draw(self, c: Canvas, box: Box, value: str, label: str, *, placeholder='',
             focus=0., caret=None, hover=0., press=0., accent=None, field_font='body',
             size=34., action_width=None, name='') -> tuple[Box, Box]:
        """Return the field and action boxes. Marks: name.field and name.action."""
        gap = c.theme.gap
        width = min(box.w*.32, box.h*2.5) if action_width is None else action_width
        if not 0 < width < box.w - gap:
            raise ValueError('action width must leave room for the field and gap')
        field = Box(box.x, box.y, box.w - width - gap, box.h)
        action = Box(box.right - width, box.y, width, box.h)
        if name:
            c.mark(name + '.field', field)
            c.mark(name + '.action', action)
        self.field(c, field, value, placeholder=placeholder, focus=focus, caret=caret,
                   accent=accent, size=size, font=field_font)
        self.action(c, action, label, press=press, hover=hover, accent=accent, size=size)
        return field, action


@dataclass(frozen=True)
class ProgressDialog:
    """Compose a replaceable frame and meter with a status label and percentage."""

    frame: Callable = window
    meter: Callable = progress_bar

    def draw(self, c: Canvas, box: Box, title: str, label: str, value: float, *,
             accent=None, close_hover=0., size=32., font='body', name='') -> Box:
        """Return the progress track. The frame returns a body and receives the name."""
        value = _fraction(value)
        accent = accent or c.theme.green
        body = self.frame(c, box, title, accent=accent, close_hover=close_hover,
                          title_size=size, bar_height=min(76., box.h*.32), name=name)
        pad = min(body.w*.08, c.theme.gap * 1.5)
        x, y = body.x + pad, body.y + .36*body.h
        size = min(size, body.h*.36)
        limit = body.w - pad*2
        # Truncate without displaying 28% at 0.29 or 100% before completion.
        percent = ceil(100 * value)
        if percent / 100 > value:
            percent -= 1
        number = c.text(f'{percent}%', body.right - pad, y,
                        size, accent, font='bold', align='right', max_width=limit*.36)
        c.text(label, x, y, size, font=font, max_width=number.x - x - pad)
        track = Box(x, body.y + .65*body.h, limit, min(20., body.h*.12))
        if name:
            c.mark(name + '.track', track)
        self.meter(c, track, value, accent=accent)
        return track
