"""Source-coordinate text panels and composable code walkthroughs."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cached_property, lru_cache
from itertools import zip_longest
import keyword
import math
import re
from typing import Callable, Mapping, Sequence

from .annotations import highlight, underline
from .camera import Camera
from .canvas import Canvas
from .model import Box, clamp

__all__ = ['Span', 'CodeBlock', 'Terminal', 'CodeDiff', 'ExplainCode', 'ExplainDiagnostic']


@dataclass(frozen=True)
class Span:
    """One-based source line, zero-based Python slice of the original characters."""

    line: int
    start: int = 0
    end: int | None = None

    def __post_init__(self):
        if self.line < 1 or self.start < 0 or (self.end is not None and self.end < self.start):
            raise ValueError(f'invalid source span: {self}')


_CPP = frozenset('''alignas alignof auto bool break case catch char class const constexpr consteval
    constinit continue co_await co_return co_yield decltype default delete do double else enum
    explicit export extern false float for friend if inline int long mutable namespace new noexcept
    nullptr operator override private protected public requires return short signed sizeof static
    static_assert struct switch template this throw true try typedef typename union unsigned using
    virtual void volatile while'''.split())
_LEXER = (
    r'''(?P<string>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(?P<comment>COMMENT)|'''
    r'(?P<number>\b(?:0[xX][\da-fA-F]+|\d+(?:\.\d+)?))|(?P<word>\w+)|\s+|::|.'
)
_LEXERS = {'cpp': re.compile(_LEXER.replace('COMMENT', r'//.*|/\*.*?(?:\*/|$)')),
           'python': re.compile(_LEXER.replace('COMMENT', r'#.*'))}
_SCRIPT = re.compile(r'[\u3000-\u9fff\uac00-\ud7af\uff00-\uffef]+|[^\u3000-\u9fff\uac00-\ud7af\uff00-\uffef]+')


@lru_cache(maxsize=2048)
def _tokens(text: str, language: str):
    """Lightweight line coloring, not a parser. Keep all raw text and whitespace."""
    if language == 'text':
        return ((0, len(text), 'ink'),)
    words = _CPP if language == 'cpp' else keyword.kwlist
    out = []
    for m in _LEXERS[language].finditer(text):
        token = m.group()
        role = {'comment': 'muted', 'string': 'green', 'number': 'gold'}.get(m.lastgroup, 'ink')
        if m.lastgroup == 'word':
            if token in words:
                role = 'violet'
            elif text[m.end():].lstrip().startswith('('):
                role = 'blue'
            elif token[0].isupper() or text.startswith('::', m.end()):
                role = 'green'
        elif token in ('(', ')', '[', ']', '{', '}', ';', '::', ','):
            role = 'muted'
        elif token in ('=', '&', '*', '+', '-', '/', '%'):
            role = 'violet'
        out.append((m.start(), m.end(), role))
    return tuple(out)


@dataclass(frozen=True)
class CodeBlock:
    """Display original lines, slices or blank spacers (None), without reflow.

    ``rows`` describes the excerpt, never a renumbered copy of the source. Pass
    a line number as target for the entire visible row or a Span for a token.
    ``box`` places the first line at y + line_height/2. Clip in a parent group
    when needed. Measurements and drawing use the same font runs before zoom.
    """

    source: str
    rows: Sequence[int | Span | None] | None = None
    size: float = 34
    line_height: float | None = None
    numbers: bool = True
    language: str = 'cpp'
    tab_size: int = 4
    font: str = 'mono'

    def __post_init__(self):
        if self.language not in ('cpp', 'python', 'text'):
            raise ValueError(f'unknown language: {self.language}, expected cpp, python or text')
        if self.tab_size < 1 or not all(math.isfinite(s) and s > 0 for s in (self.size, self.step)):
            raise ValueError('size, line_height and tab_size must be positive')
        if self.rows is not None:
            object.__setattr__(self, 'rows', tuple(self.rows))

    @property
    def step(self) -> float:
        return self.size * 1.6 if self.line_height is None else self.line_height

    @cached_property
    def _lines(self):
        return self.source.splitlines()

    def _line(self, line: int) -> str:
        if not 1 <= line <= len(self._lines):
            raise ValueError(f'line {line} outside source lines 1..{len(self._lines)}')
        return self._lines[line - 1]

    @cached_property
    def _view(self) -> dict[int, tuple[int, Span]]:
        rows = self.rows if self.rows is not None else range(1, len(self._lines) + 1)
        view = {}
        for i, row in enumerate(rows):
            if row is None:
                continue
            s = Span(row) if isinstance(row, int) else row
            length = len(self._line(s.line))
            end = length if s.end is None else s.end
            if end > length or s.line in view:
                raise ValueError(f'out-of-range or duplicate excerpt: {s}')
            view[s.line] = (i, Span(s.line, s.start, end))
        return view

    def find(self, line: int, text: str, *, occurrence: int = 1) -> Span:
        """Locate a non-overlapping occurrence on a specific original line."""
        if not text or occurrence < 1:
            raise ValueError('find needs non-empty text and a one-based occurrence')
        raw = self._line(line)
        start = 0
        for _ in range(occurrence):
            at = raw.find(text, start)
            if at < 0:
                raise ValueError(f'line {line} has no occurrence {occurrence} of {text!r}')
            start = at + len(text)
        return Span(line, at, start)

    def _resolve(self, target: int | Span) -> Span:
        line = target if isinstance(target, int) else target.line
        if line not in self._view:
            raise ValueError(f'line {line} not displayed in this excerpt')
        _, row = self._view[line]
        if isinstance(target, int):
            return row
        end = len(self._line(line)) if target.end is None else target.end
        if target.start < row.start or end > row.end:
            raise ValueError(f'{target} outside displayed columns {row.start}:{row.end}')
        return Span(line, target.start, end)

    def _origin(self, c: Canvas, box: Box) -> tuple[float, float]:
        gutter = c.measure(str(len(self._lines)), self.size * .8, 'mono') + self.size if self.numbers else 0
        return box.x + gutter, box.y + self.step / 2

    def _runs(self, row: Span, target: Span | None):
        # Expand tabs against the original line, even after eliding indentation.
        raw = self._line(row.line)
        text = raw.expandtabs(self.tab_size)

        def column(i):
            return len(raw[:i].expandtabs(self.tab_size))

        left, right = column(row.start), column(row.end)
        start, end = (column(target.start), column(target.end)) if target else (right, right)
        for a, b, role in _tokens(text, self.language):
            a, b = max(a, left), min(b, right)
            if a >= b:
                continue
            for run in _SCRIPT.finditer(text, a, b):
                font = 'body' if ord(run[0][0]) >= 0x3000 else self.font
                i, j = run.span()
                for first, last, selected in ((i, min(j, start), False), (max(i, start), min(j, end), True),
                                              (max(i, end), j, False)):
                    if last > first:
                        yield text[first:last], role, font, selected

    def span(self, c: Canvas, box: Box, target: int | Span) -> Box:
        """Measure the target in local coordinates without drawing anything."""
        s = self._resolve(target)
        i, row = self._view[s.line]
        x, y = self._origin(c, box)
        if s.start == s.end:
            row = Span(row.line, row.start, s.start)
        width = 0.
        for text, _, font, selected in self._runs(row, s):
            if not selected and width:
                break
            if selected:
                width += c.measure(text, self.size, font)
            else:
                x += c.measure(text, self.size, font)
        return Box(x, y + i * self.step - self.size / 2, width, self.size)

    def draw(self, c: Canvas, box: Box, *, target: int | Span | None = None, progress=1.,
             color=None, selection=highlight, dim=1., colors: Mapping[int, str] | None = None,
             opacity: Mapping[int, float] | None = None, tag='') -> Box | None:
        """Draw, returning the local target box. ``dim`` affects only context.

        ``colors`` and ``opacity`` use original line numbers. ``tag`` applies to
        context only, so deliberate cropping cannot suppress a lost focus.
        """
        s = self._resolve(target) if target is not None else None
        focus = self.span(c, box, s) if s is not None else None
        if focus and selection:
            selection(c, focus, progress, color)
        x, y = self._origin(c, box)
        for line, (i, row) in self._view.items():
            alpha = (opacity or {}).get(line, 1.)
            if alpha <= 0:
                continue
            active = s is not None and line == s.line
            cy = y + i * self.step
            if self.numbers:
                with c.group(opacity=alpha * (1 if active else dim)):
                    c.text(str(line), x - .65 * self.size, cy, self.size * .8,
                           (color or c.theme.gold) if active else c.theme.muted,
                           font='mono', align='right', tag=tag)
            pos = x
            for text, role, font, selected in self._runs(row, s if active else None):
                ink = (colors or {}).get(line, getattr(c.theme, role))
                with c.group(opacity=alpha * (1 if selected else dim)):
                    pos = c.text(text, pos, cy, self.size, ink, font=font, tag='' if selected else tag).right
        return focus


@dataclass(frozen=True)
class Terminal(CodeBlock):
    """A command with optional type-on cursor, followed by original output lines."""

    source: str = ''
    numbers: bool = False
    language: str = 'text'
    command: str = ''

    def _origin(self, c, box):
        x, y = super()._origin(c, box)
        return x, y + (self.step if self.command else 0)

    def draw(self, c: Canvas, box: Box, *, command_progress=1., cursor=False, **style) -> Box | None:
        if self.command:
            n = self.size
            x, y = box.x, box.y + self.step / 2
            with c.group(opacity=style.get('dim', 1.)):
                c.line([(x, y - n*.32), (x + n*.34, y), (x, y + n*.32)], c.theme.green, n*.1)
                command = self.command[:round(len(self.command) * clamp(command_progress))]
                b = c.text(command, x + n*1.2, y, n, font='bold', tag=style.get('tag', ''))
                if cursor:
                    c.rect(Box(b.right + n*.12, b.y, n*.1, n), c.theme.green, 2)
        return super().draw(c, box, **style)


@dataclass(frozen=True)
class CodeDiff:
    """Align both versions, preserving original line numbers through insertions."""

    before: str
    after: str
    size: float = 30
    line_height: float | None = None
    language: str = 'cpp'

    @cached_property
    def _alignment(self):
        matcher = SequenceMatcher(None, self.before.splitlines(), self.after.splitlines(), autojunk=False)
        rows = []
        for op, a, b, x, y in matcher.get_opcodes():
            for left, right in zip_longest(range(a + 1, b + 1), range(x + 1, y + 1)):
                rows.append((left, right, op != 'equal'))
        return rows

    def draw(self, c: Canvas, box: Box, *, gap=None):
        """Lay out both revisions with matching vertical positions for common lines."""
        gap = c.theme.gap if gap is None else gap
        width = (box.w - gap) / 2
        for side, (source, color, sign) in enumerate(((self.before, c.theme.red, '-'),
                                                     (self.after, c.theme.green, '+'))):
            area = Box(box.x + side * (width + gap), box.y, width, box.h)
            rows = tuple(row[side] for row in self._alignment)
            block = CodeBlock(source, rows, self.size, self.line_height, language=self.language)
            for i, row in enumerate(self._alignment):
                if row[side] is not None and row[2]:
                    b = Box(area.x, area.y + i * block.step, width, block.step)
                    highlight(c, b, color=color, opacity=.15)
                    c.text(sign, b.x + self.size * .15, b.cy, self.size, color, font='bold')
            block.draw(c, Box(area.x + self.size, area.y, width - self.size, area.h))


@dataclass(frozen=True)
class ExplainCode:
    """Replace any component independently. Marks get (canvas, target, progress, color).

    A camera factory takes (canvas, viewport, local target) and returns a Camera.
    The optional named mark is in world coordinates. The returned box is in the
    caller's coordinates, including camera motion but not outer transformations.
    """

    block: CodeBlock
    target: int | Span
    selection: Callable | None = highlight
    annotation: Callable | None = underline
    camera: Callable[[Canvas, Box, Box], Camera] | None = None

    def draw(self, c: Canvas, box: Box, *, progress=1., color=None, mark=None, **style) -> Box:
        """Draw the components, optionally register the target and return its projection."""
        focus = self.block.span(c, box, self.target)
        cam = self.camera(c, box, focus) if self.camera else None
        with cam.apply(c) if cam else nullcontext():
            self.block.draw(c, box, target=self.target, progress=progress, color=color,
                            selection=self.selection, **style)
            if mark:
                c.mark(mark, focus)
            if self.annotation:
                self.annotation(c, focus, progress, color)
        return cam.project(focus) if cam else focus


@dataclass(frozen=True)
class ExplainDiagnostic(ExplainCode):
    """A terminal walkthrough with optional camera push and a warning accent."""

    block: Terminal

    def draw(self, c: Canvas, box: Box, *, zoom=0., max_zoom=3., color=None, **style) -> Box:
        """Apply a diagnostic accent and zoom toward the target within the viewport."""
        recipe = self
        if self.camera is None and zoom:
            def push(canvas, viewport, focus):
                return Camera(viewport).focus(focus, zoom, max_zoom=max_zoom)

            recipe = ExplainCode(self.block, self.target, self.selection, self.annotation, push)
        return ExplainCode.draw(recipe, c, box, color=color or c.theme.red, **style)
