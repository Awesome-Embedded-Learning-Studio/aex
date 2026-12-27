"""Plan edits in source seconds, with local cues and an exact output frame clock."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from fractions import Fraction
import json
import math
from pathlib import Path
from types import MappingProxyType
from typing import Callable, Mapping

from .canvas import Canvas, Scene
from .media import frame_count

__all__ = ['Shot', 'Edit', 'Position']


@dataclass(frozen=True)
class Shot:
    """A half-open interval in one named recording. Cue values use the source clock."""

    name: str
    take: str
    start: float
    end: float
    cues: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self):
        if not self.name or not self.take or not 0 <= self.start < self.end or not math.isfinite(self.end):
            raise ValueError(f'{self.name}: expected a take and 0 <= start < end')
        for label, t in self.cues.items():
            if not label or not self.start <= t < self.end:
                raise ValueError(f'{self.name}: cue {label!r} outside [{self.start}, {self.end})')
        object.__setattr__(self, 'cues', MappingProxyType(dict(self.cues)))

    @property
    def duration(self) -> float:
        return float(Fraction(str(self.end)) - Fraction(str(self.start)))

    def scene(self, draw: Callable[[Canvas], None], **style) -> Scene:
        """Bind this shot to a draw function. The function receives local seconds."""
        times = {k: float(Fraction(str(v)) - Fraction(str(self.start))) for k, v in self.cues.items()}
        return Scene(self.name, self.duration, draw, cues=times, **style)


@dataclass(frozen=True)
class Position:
    shot: Shot
    frame: int
    output: Fraction
    local: Fraction
    source: Fraction


class Edit:
    """Concatenate shot frame ranges without rounding seconds at every lookup."""

    def __init__(self, shots, fps=30):
        self.shots = tuple(shots)
        self.fps = Fraction(str(fps))
        if not self.shots or self.fps <= 0:
            raise ValueError('provide at least one shot and a positive frame rate')
        starts, total = {}, 0
        for s in self.shots:
            if s.name in starts:
                raise ValueError(f'duplicate shot: {s.name}')
            starts[s.name] = total
            total += frame_count(s.duration, self.fps)
        self.starts = MappingProxyType(starts)
        self._first = tuple(starts.values())
        self.frames = total

    @classmethod
    def load(cls, path) -> Edit:
        """Read a UTF-8 JSON object with fps and shots. No scene code is evaluated."""
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        return cls((Shot(**s) for s in data['shots']), data.get('fps', 30))

    def locate(self, frame: int) -> Position:
        """Map one output frame to its shot, local time, and original take time."""
        if type(frame) is not int or not 0 <= frame < self.frames:
            raise IndexError(f'frame {frame} outside [0,{self.frames})')
        i = bisect_right(self._first, frame) - 1
        shot = self.shots[i]
        local = (frame-self._first[i]) / self.fps
        return Position(shot, frame, frame / self.fps, local, Fraction(str(shot.start)) + local)

    def compose(self, name: str, painters: Mapping[str, Callable[[Canvas], None]], **style) -> Scene:
        """Return a visual cut sequence. Audio tracks are handled separately."""
        scenes = {s.name: s.scene(painters[s.name], **style) for s in self.shots}
        duration = float(self.frames / self.fps)

        def draw(c):
            i = min(self.frames-1, int(math.floor(c.t * float(self.fps) + 1e-9)))
            pos = self.locate(i)
            frame = scenes[pos.shot.name].frame(float(pos.local))
            c.background = frame.background
            c.ops.extend(frame.ops)
            c.targets.update(frame.targets)
            c.target_states.update(frame.target_states)

        return Scene(name, duration, draw, cues={k: float(v / self.fps) for k,v in self.starts.items()}, **style)
