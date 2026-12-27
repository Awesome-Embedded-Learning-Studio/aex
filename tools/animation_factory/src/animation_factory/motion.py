"""Compose property changes in seconds, compile once, then sample in any order.

    plan = (Timeline({'enter': 1, 'close': 3})
            .add(state('open', True))
            .add(tween('alpha', 0, 1, .5), at='enter')
            .add(state('open', False), at='close').compile())

    def draw(c):
        frame = plan.at(c.t)
        if frame['open']:
            with fade_in(c, frame['alpha']):
                c.rect(Box(100, 80, 320, 240), c.theme.panel)

Keep values immutable and custom callbacks pure. No frame depends on playback
history. Durations and cue times are rounded to nanoseconds at composition and
query boundaries so e.g. 0.1 + 0.2 and 0.3 denote the same cut.
"""

from __future__ import annotations

from bisect import bisect_right
from contextlib import AbstractContextManager
from dataclasses import dataclass, field, replace
import math
from operator import attrgetter
import re
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .camera import Camera
from .canvas import Canvas
from .model import Box, clamp, mix

__all__ = [
    'Camera', 'Timeline', 'Schedule', 'Clip', 'Span',
    'linear', 'smooth', 'ease_in', 'ease_out', 'spring', 'interpolate',
    'tween', 'keyframes', 'state', 'sequence', 'parallel', 'stagger',
    'delay', 'wait', 'repeat', 'reverse',
    'fade_in', 'fade_out', 'slide', 'wipe', 'typewriter',
]

Ease = Callable[[float], float]
Blend = Callable[[Any, Any, float], Any]
When = float | str
_MISSING = object()
_START = attrgetter('start')


def _finite(x: float, label: str) -> float:
    if isinstance(x, bool) or not isinstance(x, (float, int)) or not math.isfinite(x):
        raise ValueError(f'{label} must be a finite number, got {x!r}')
    return x


def _seconds(x: float, label: str = 'time') -> float:
    return round(_finite(x, label), 9)


def _duration(x: float) -> float:
    value = _seconds(x, 'duration')
    if value < 0:
        raise ValueError(f'duration must be non-negative, got {x}')
    return value


def _name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError('expected a non-empty property or cue name')
    return name


def _resolve(cues: Mapping[str, float], when: When) -> float:
    if isinstance(when, str):
        if when not in cues:
            raise KeyError(f'unknown cue: {when!r}')
        return cues[when]
    return _seconds(when)


def linear(p: float) -> float:
    """Clamp progress to the unit interval."""
    return clamp(_finite(p, 'progress'))


def smooth(p: float) -> float:
    """Smoothstep, matching Canvas.progress at both ends and in between."""
    u = linear(p)
    return u * u * (3 - 2 * u)


def ease_in(p: float) -> float:
    """Accelerate from rest."""
    return linear(p) ** 2


def ease_out(p: float) -> float:
    """Decelerate to rest."""
    return 1 - (1 - linear(p)) ** 2


def spring(p: float, *, cycles: float = 2, decay: float = 6) -> float:
    """Damped oscillation with overshoot and exact endpoints."""
    if _finite(cycles, 'cycles') <= 0 or _finite(decay, 'decay') < 0:
        raise ValueError('spring needs positive cycles and non-negative decay')
    u = linear(p)
    return 1 - (1 - u) * math.exp(-decay * u) * math.cos(math.tau * cycles * u)


def interpolate(a: Any, b: Any, p: float) -> Any:
    """Blend scalars, numeric tuples, boxes, camera poses or #RRGGBB colors.

    Numeric values may overshoot. Colors saturate at the endpoints. Use state()
    for switches, or pass tween(..., blend=...) for a domain-specific value.
    """
    _finite(p, 'progress')

    def scalar(x, y):
        return _finite(x, 'start value') + (_finite(y, 'end value') - x) * p

    if isinstance(a, Camera) and isinstance(b, Camera):
        return a.to(b, p)
    if isinstance(a, Box) and isinstance(b, Box):
        return Box(scalar(a.x, b.x), scalar(a.y, b.y), scalar(a.w, b.w), scalar(a.h, b.h))
    if isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b) and a:
        return tuple(scalar(x, y) for x, y in zip(a, b))
    if all(isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', v) for v in (a, b)):
        return mix(a, b, p)
    if type(a) in (int, float) and type(b) in (int, float):
        return scalar(a, b)
    raise ValueError(f'cannot interpolate {a!r} to {b!r}, use state() or a custom blend')


@dataclass(frozen=True)
class Span:
    """A property write over [start, end), or an instant when start == end.

    The sampler receives elapsed seconds within this span. An interpolated
    property exposes its first value before its first span, an event does not.
    """

    name: str
    start: float
    end: float
    sample: Callable[[float], Any] = field(repr=False)
    prefill: bool = True

    def __post_init__(self):
        _name(self.name)
        if not 0 <= _seconds(self.start) <= _seconds(self.end) or not callable(self.sample):
            raise ValueError(f'invalid span: {self}')


@dataclass(frozen=True)
class Clip:
    """A reusable, relative-time group of writes. Use the constructors below."""

    duration: float
    spans: tuple[Span, ...] = ()

    def __post_init__(self):
        duration = _duration(self.duration)
        for span in self.spans:
            if _seconds(span.end) > duration:
                raise ValueError(f'{span} exceeds clip duration {duration}')


def state(name: str, value: Any) -> Clip:
    """Set a property at this instant and hold it until the next write."""
    return Clip(0, (Span(name, 0, 0, lambda _: value, prefill=False),))


def tween(name: str, start: Any, end: Any, duration: float, *, ease: Ease = smooth,
          blend: Blend = interpolate) -> Clip:
    """Interpolate a property between explicit endpoint values over positive time."""
    d = _duration(duration)
    if not d:
        raise ValueError(f'{name}: tween needs positive duration, use state() for an instant')
    if not callable(ease) or not callable(blend):
        raise TypeError(f'{name}: ease and blend must be callable')
    if blend is interpolate:
        interpolate(start, end, .5)  # Catch unsupported value pairs before rendering.

    def sample(t):
        if t <= 0:
            return start
        if t >= d:
            return end
        return blend(start, end, _finite(ease(t / d), f'{name} easing result'))

    return Clip(d, (Span(name, 0, d, sample),))


def keyframes(name: str, *frames: tuple[float, Any], ease: Ease = smooth,
              blend: Blend = interpolate, discrete: bool = False) -> Clip:
    """Build a track from increasing (local second, value) pairs.

    Each continuous interval starts its own easing curve. Discrete frames are
    instantaneous state changes, so their gaps can contain other writes.
    """
    if not frames or (len(frames) < 2 and not discrete):
        raise ValueError(f'{name}: expected two keyframes or at least one discrete frame')
    times = [_duration(t) for t, _ in frames]
    if any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError(f'{name}: keyframe times must be strictly increasing')
    if discrete:
        return parallel(*(delay(t, state(name, value))
                          for t, (_, value) in zip(times, frames)))
    return sequence(wait(times[0]), *(
        tween(name, frames[i - 1][1], frames[i][1], times[i] - times[i - 1],
              ease=ease, blend=blend) for i in range(1, len(times))))


def _shift(clip: Clip, seconds: float) -> tuple[Span, ...]:
    return tuple(replace(s, start=_seconds(seconds + s.start), end=_seconds(seconds + s.end))
                 for s in clip.spans)


def wait(seconds: float) -> Clip:
    """Reserve time without writing any property."""
    return Clip(_duration(seconds))


def delay(seconds: float, clip: Clip) -> Clip:
    """Start a clip after the given local delay."""
    return sequence(wait(seconds), clip)


def sequence(*clips: Clip) -> Clip:
    """Run clips end to end. A state change takes no time."""
    t, spans = 0., []
    for clip in clips:
        spans.extend(_shift(clip, t))
        t = _seconds(t + clip.duration)
    return Clip(t, tuple(spans))


def parallel(*clips: Clip) -> Clip:
    """Start together and finish when the longest clip finishes."""
    return Clip(max((c.duration for c in clips), default=0),
                tuple(s for c in clips for s in c.spans))


def stagger(gap: float, *clips: Clip) -> Clip:
    """Offset consecutive start times by gap seconds."""
    step = _duration(gap)
    return parallel(*(delay(i * step, clip) for i, clip in enumerate(clips)))


class Schedule:
    """Compiled tracks indexed by property and start time, without a playhead.

    Writes to the same property may touch but cannot overlap or start at the
    same instant. Gaps hold the previous value. The last value persists after
    the schedule. Query by scene-local second or by cue name.
    """

    def __init__(self, clip: Clip, cues: Mapping[str, float] | None = None):
        self.duration = clip.duration
        self.cues = MappingProxyType({_name(k): _seconds(v) for k, v in (cues or {}).items()})
        for name, t in self.cues.items():
            if not 0 <= t <= self.duration:
                raise ValueError(f'cue {name!r} at {t}s outside [0, {self.duration}]')
        tracks: dict[str, list[Span]] = {}
        for span in sorted(clip.spans, key=_START):
            track = tracks.setdefault(span.name, [])
            if track and (track[-1].end > span.start or track[-1].start == span.start):
                prev = track[-1]
                raise ValueError(f'conflicting writes to {span.name!r}: '
                                 f'[{prev.start}, {prev.end}] and [{span.start}, {span.end}]')
            track.append(span)
        self.tracks = MappingProxyType({k: tuple(v) for k, v in tracks.items()})

    def time(self, when: When) -> float:
        """Resolve a cue or numeric second, also allowing numeric pre-roll."""
        return _resolve(self.cues, when)

    def _sample(self, name: str, t: float):
        track = self.tracks.get(name)
        if not track:
            return _MISSING
        i = bisect_right(track, t, key=_START) - 1
        if i < 0:
            return track[0].sample(0) if track[0].prefill else _MISSING
        span = track[i]
        return span.sample(_seconds(min(t, span.end) - span.start))

    def value(self, name: str, when: When, default: Any = _MISSING) -> Any:
        """Sample one property, raising KeyError if unset and no default is given."""
        t = self.time(when)
        result = self._sample(name, t)
        if result is not _MISSING:
            return result
        if default is _MISSING:
            raise KeyError(f'property {name!r} unset at {t}s')
        return default

    def at(self, when: When) -> dict[str, Any]:
        """Sample every property that has a value at the requested time."""
        t = self.time(when)
        return {key: v for key in self.tracks if (v := self._sample(key, t)) is not _MISSING}


class Timeline:
    """Place clips at numeric times or previously defined cues, then compile."""

    def __init__(self, cues: Mapping[str, float] | None = None):
        self._cues = {_name(k): _duration(v) for k, v in (cues or {}).items()}
        self._clips: list[Clip] = []

    def time(self, when: When, *, offset: float = 0) -> float:
        """Resolve a placement. A negative offset may lead a spoken cue."""
        t = _seconds(_resolve(self._cues, when) + _seconds(offset, 'offset'))
        if t < 0:
            raise ValueError(f'{when!r} with offset {offset} precedes scene start')
        return t

    def cue(self, name: str, at: When, *, offset: float = 0) -> Timeline:
        """Add a named time, optionally relative to another cue."""
        if _name(name) in self._cues:
            raise ValueError(f'duplicate cue: {name!r}')
        self._cues[name] = self.time(at, offset=offset)
        return self

    def add(self, clip: Clip, at: When = 0, *, offset: float = 0) -> Timeline:
        """Place a clip without advancing a cursor. Use sequence() for serial work."""
        self._clips.append(delay(self.time(at, offset=offset), clip))
        return self

    def keyframes(self, name: str, *frames: tuple[When, Any], **options) -> Timeline:
        """Add keyframes at absolute scene times or cues using keyframes() options."""
        return self.add(keyframes(name, *((self.time(t), v) for t, v in frames), **options))

    def compile(self, duration: float | None = None) -> Schedule:
        """Freeze a snapshot, checking conflicts and an optional scene time limit."""
        clip = parallel(*self._clips)
        if duration is None:
            duration = max(clip.duration, max(self._cues.values(), default=0))
        duration = _duration(duration)
        if clip.duration > duration:
            raise ValueError(f'clip ends at {clip.duration}s after scene end {duration}s')
        return Schedule(Clip(duration, clip.spans), self._cues)


def _cycles(clip: Clip, count: int, alternate: bool, backwards: bool) -> Clip:
    # Evaluate the entire child track, including holds and point events, in its
    # own clock. Do not unroll repeated clips or reverse individual easings.
    child = Schedule(clip)
    period = round(clip.duration * 1_000_000_000)
    if not period:
        return clip
    duration = _seconds(clip.duration * count)

    def sampler(name):
        def sample(t):
            index, ticks = divmod(round(t * 1_000_000_000), period)
            if index >= count:
                index, ticks = count - 1, period
            if backwards or (alternate and index % 2):
                ticks = period - ticks
            return child._sample(name, ticks / 1_000_000_000)
        return sample

    return Clip(duration, tuple(Span(name, 0, duration, sampler(name), track[0].prefill)
                                for name, track in child.tracks.items()))


def repeat(clip: Clip, count: int, *, alternate: bool = False) -> Clip:
    """Restart a clip count times, optionally playing odd cycles backwards.

    Each cycle starts from its own initial state. Each repeated property is
    reserved throughout the loop, including waits. The final endpoint is held.
    """
    if type(count) is not int or count < 1:
        raise ValueError('repeat count must be a positive integer')
    return _cycles(clip, count, alternate, False)


def reverse(clip: Clip) -> Clip:
    """Sample each property at duration - t, reserving it for the entire clip."""
    return _cycles(clip, 1, False, True)


def fade_in(c: Canvas, p: float) -> AbstractContextManager[Canvas]:
    """Multiply the group's opacity by progress."""
    return c.group(opacity=linear(p))


def fade_out(c: Canvas, p: float) -> AbstractContextManager[Canvas]:
    """Multiply the group's opacity by one minus progress."""
    return c.group(opacity=1 - linear(p))


def slide(c: Canvas, p: float, dx: float = 0, dy: float = 24) -> AbstractContextManager[Canvas]:
    """Enter from a local offset, allowing overshoot. Pass 1 - p for an exit."""
    remaining = 1 - _finite(p, 'progress')
    return c.group(x=dx * remaining, y=dy * remaining)


def wipe(c: Canvas, box: Box, p: float, direction: str = 'right', *,
         radius: float = 0) -> AbstractContextManager[Canvas]:
    """Reveal a box toward right, left, down or up. Pass 1 - p to erase it."""
    u = linear(p)
    if direction not in ('right', 'left', 'down', 'up'):
        raise ValueError(f'invalid wipe direction: {direction!r}')
    if _finite(radius, 'wipe radius') < 0:
        raise ValueError('wipe radius must be non-negative')
    w = box.w * u if direction in ('right', 'left') else box.w
    h = box.h * u if direction in ('down', 'up') else box.h
    clip = Box(box.right - w if direction == 'left' else box.x,
               box.bottom - h if direction == 'up' else box.y, w, h)
    return c.group(clip=clip, radius=radius, opacity=1 if w and h else 0)


def typewriter(text: str, p: float) -> str:
    """Reveal a prefix in Unicode code points. The full text appears at p=1."""
    return text[:math.floor(len(text) * linear(p))]
