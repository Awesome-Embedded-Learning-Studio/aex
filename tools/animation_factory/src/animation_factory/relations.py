"""Pure, time-indexed connections for teaching diagrams, independent of their layout."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
import math
from typing import Iterable

from .annotations import Path
from .canvas import Canvas
from .effects import route, trace
from .model import Point
from .motion import smooth

__all__ = ['Link', 'Relations']


def _time(t):
    if isinstance(t, bool) or not math.isfinite(t) or t < 0:
        raise ValueError('expected nonnegative finite seconds')
    return round(t, 9)


@dataclass(frozen=True)
class Link:
    """One directed interval [start, end). An omitted end keeps the link alive."""

    source: str
    target: str
    start: float = 0.
    end: float | None = None

    def __post_init__(self):
        if not all(isinstance(k, str) and k.strip() for k in (self.source, self.target)):
            raise ValueError('link needs two nonempty mark names')
        object.__setattr__(self, 'start', _time(self.start))
        if self.end is not None:
            object.__setattr__(self, 'end', _time(self.end))
            if self.end <= self.start:
                raise ValueError(f'{self.source}: end must follow start')

    def active(self, t: float) -> bool:
        """Test the event clock, not the arrow's reveal or exit animation."""
        t = _time(t)
        return self.start <= t and (self.end is None or t < self.end)

    def draw(self, c: Canvas, *, grow=.4, retract=.4, color=None, width=4.,
             start: Point = (1., .5), end: Point = (0., .5), bend=0.) -> Path | None:
        """Grow up to start, retract from end. Keep both marks until retraction finishes."""
        grow, retract = _time(grow), _time(retract)
        since = c.at(self.start)
        if since < -grow or (self.end is not None and c.at(self.end) >= retract):
            return None
        p = 1. if not grow else smooth(1 + since / grow)
        q = 0. if self.end is None or not retract else smooth(c.at(self.end) / retract)
        path = route(c, self.source, self.target, start=start, end=end, bend=bend)
        trace(c, path, p, release=q, color=color, width=width)
        return path


class Relations:
    """Count incoming links of one kind. Keep observers separate from owners."""

    def __init__(self, links: Iterable[Link]):
        self.links = tuple(links)
        events = defaultdict(lambda: defaultdict(int))
        ends = {}
        for link in sorted(self.links, key=lambda x: x.start):
            pair = link.source, link.target
            if link.start < ends.get(pair, 0.):
                raise ValueError(f'overlapping intervals for {pair}')
            ends[pair] = math.inf if link.end is None else link.end
            events[link.target][link.start] += 1
            if link.end is not None:
                events[link.target][link.end] -= 1
        self._tracks = {}
        for target, deltas in events.items():
            times, values = [], [0]
            for t, delta in sorted(deltas.items()):
                if delta:  # Simultaneous transfers do not flash through zero.
                    times.append(t)
                    values.append(values[-1] + delta)
            self._tracks[target] = tuple(times), tuple(values)

    def count(self, target: str, t: float) -> int:
        """Return the exact count, including events at t. Unknown targets are errors."""
        times, values = self._tracks[target]
        return values[bisect_right(times, _time(t))]

    def roll(self, target: str, t: float, duration=.4) -> tuple[int, int, float]:
        """Arguments for rolling_number. Finish before the next event, even on rapid cuts."""
        t, duration = _time(t), _time(duration)
        times, values = self._tracks[target]
        i = bisect_right(times, t)
        if not i or not duration or times[i-1] == 0:
            return values[i], values[i], 1.
        if i < len(times):
            duration = min(duration, times[i] - times[i-1])
        return values[i-1], values[i], smooth((t-times[i-1]) / duration)
