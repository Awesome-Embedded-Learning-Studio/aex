"""Bounded, machine-readable checks on scene geometry and rendered media."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from fractions import Fraction
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import subprocess
from typing import Iterable

import numpy as np

from .canvas import Canvas, Scene
from .media import frame_count
from .model import Box, metrics

__all__ = ['Issue', 'Report', 'inspect_frame', 'check_scene', 'audit_video', 'contrast']


@dataclass(frozen=True)
class Issue:
    kind: str
    component: str
    seconds: float
    expected: str
    actual: str


@dataclass
class Report:
    """Keep one example per issue and component, counting every occurrence."""

    scene: str
    frames: int = 0
    labels: int = 0
    occurrences: int = 0
    examples: dict[tuple[str, str], Issue] = field(default_factory=dict)

    def add(self, issue: Issue):
        """Count this occurrence and keep a bounded set of representative examples."""
        self.occurrences += 1
        if len(self.examples) < 64:
            self.examples.setdefault((issue.kind, issue.component), issue)

    def summary(self):
        """Return serializable counts and representative findings."""
        return {'scene': self.scene, 'frames': self.frames, 'labels': self.labels,
                'occurrences': self.occurrences, 'examples': [asdict(i) for i in self.examples.values()]}


@lru_cache(maxsize=2048)
def _luma(color):
    rgb = (n / 255 for n in bytes.fromhex(color[1:]))
    linear = (n / 12.92 if n <= .04045 else ((n + .055) / 1.055)**2.4 for n in rgb)
    return sum(w * n for w, n in zip((.2126, .7152, .0722), linear, strict=True))


def contrast(a: str, b: str) -> float:
    """Relative luminance contrast of two opaque sRGB colors."""
    lo, hi = sorted((_luma(a), _luma(b)))
    return (hi + .05) / (lo + .05)


def _coords(b):
    return str(tuple(round(v, 2) for v in (b.x, b.y, b.right, b.bottom)))


def _clipped(box, clips, tolerance=.5):
    # A rounded rectangle is the inset rectangle dilated by a disk. Since it
    # is convex, testing the four corners suffices for axis-aligned ink boxes.
    for clip, radius in clips:
        if not clip.contains(box, tolerance):
            return f'clip {_coords(clip)}'
        r = min(radius, clip.w/2, clip.h/2)
        if r > 0:
            dx = max(0, clip.x+r-box.x, box.right-clip.right+r)
            dy = max(0, clip.y+r-box.y, box.bottom-clip.bottom+r)
            if math.hypot(dx, dy) > r + tolerance:
                return f'clip {_coords(clip)} radius {r:g}'
    return None


def inspect_frame(c: Canvas, report: Report, *, min_font=22., min_contrast=2.,
                  safe=0., required: Iterable[str] = ()):
    """Check ink boxes, designated targets and simple opaque occlusion in draw order.

    Use tag='crop' on peripheral text that is meant to leave the viewport. Named
    targets are checked independently. No inference is made about spoken words.
    """
    report.frames += 1
    screen = Box(0, 0, c.width, c.height).inset(safe)
    labels, backgrounds = [], []

    def issue(kind, name, expected, actual):
        report.add(Issue(kind, name, round(c.t, 6), expected, actual))

    for key in set(required) | ({'focus'} if 'focus' in c.targets else set()):
        b = c.targets.get(key)
        if not b or not b.w or not b.h or not screen.contains(b):
            issue('focus', key, f'visible inside {_coords(screen)}', _coords(b) if b else 'missing')
        elif key in c.target_states:
            state = c.target_states[key]
            reason = _clipped(b, state.clips)
            if reason or state.opacity == 0:
                issue('focus', key, f'visible {_coords(b)}', reason or 'zero opacity')

    for op in c.ops:
        s = op.state
        if op.kind == 'rect' and op.fill and s.opacity == 1 and not s.angle:
            b, radius = op.args
            area = s.bounds(b.inset(radius * .3))
            for clip, _ in s.clips:
                area = area.intersection(clip)
            for box, name in labels:
                if area.contains(box):
                    issue('covered', name, 'visible text', f'behind {op.tag or _coords(area)}')
            backgrounds.append((area, op.fill))
        if op.kind != 'text':
            continue
        report.labels += 1
        text, x, y, size, face = op.args
        left, top, right, bottom = metrics(face, size, text)[1]
        ink = s.bounds(Box(x+left, y+top, right-left, bottom-top))
        name = '/'.join(filter(None, (s.name, op.tag, text[:36])))
        viewport = screen
        for clip, _ in s.clips:
            viewport = viewport.intersection(clip)
        crop = _clipped(ink, s.clips)
        if crop or not viewport.contains(ink, .5):
            if op.tag != 'crop':
                issue('bounds', name, crop or _coords(viewport), _coords(ink))
            ink = viewport.intersection(ink)
        if not ink.w or not ink.h:
            continue
        if size * s.scale < min_font:
            issue('size', name, f'>= {min_font:g}', f'{size*s.scale:.2f}')
        for b, prev in labels:
            if min(ink.right, b.right) - max(ink.x, b.x) > 3 and min(ink.bottom, b.bottom) - max(ink.y, b.y) > 4:
                issue('overlap', name, 'separate ink boxes', f'{_coords(ink)} vs {prev} {_coords(b)}')
        labels.append((ink, name))
        if s.opacity == 1 and min_contrast:
            bg = next((color for area, color in reversed(backgrounds) if area.contains(ink)), c.background)
            ratio = contrast(op.fill, bg)
            if ratio < min_contrast:
                issue('contrast', name, f'>= {min_contrast:g}', f'{ratio:.2f} on {bg}')
    return report


def check_scene(scene: Scene, *, fps=30, stride=1, times=None, **checks) -> Report:
    """Inspect the output clock or selected local times without allocating images."""
    fps = Fraction(str(fps))
    if stride < 1 or fps <= 0:
        raise ValueError('invalid sampling rate')
    checks['required'] = tuple(checks.get('required', ()))
    if times is None:
        count = frame_count(scene.duration, fps)
        indices = set(range(0, count, stride)) | {count - 1}
        indices.update(min(count-1, round(t*float(fps))) for t in scene.cues.values())
        times = (float(i/fps) for i in sorted(indices))
    result = Report(scene.name)
    for t in times:
        inspect_frame(scene.frame(t), result, **checks)
    if not result.frames:
        raise ValueError('no frames selected for inspection')
    return result


def _audio(path, start, seconds):
    data = subprocess.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-ss', str(start),
                                    '-i', str(path), '-t', str(seconds), '-vn', '-ac', '1',
                                    '-ar', '8000', '-f', 'f32le', '-'])
    return np.frombuffer(data, dtype='<f4').astype('float64')


def _voice(movie, source, start, duration):
    # Compare three short independent regions. The input and output may have
    # different sample rates. Silence is not evidence of synchronization.
    seconds = min(3., duration * .28)
    matches = []
    for fraction in (.18, .5, .82):
        t = max(0., fraction * duration - seconds / 2)
        a, b = _audio(source, start+t, seconds), _audio(movie, t, seconds)
        n = min(len(a), len(b))
        if n < max(16, round(seconds*8000) - 8):
            matches.append({'time': round(t, 3), 'error': 'short audio window'})
            continue
        a, b = a[:n], b[:n]
        strength_a, strength_b = np.linalg.norm(a), np.linalg.norm(b)
        if min(strength_a, strength_b) < 1e-9:
            reason = 'silent source' if strength_a < 1e-9 else 'missing output voice'
            matches.append({'time': round(t, 3), 'error': reason})
            continue
        corr = np.fft.irfft(np.fft.rfft(b) * np.fft.rfft(a).conj(), n=n) / (strength_a*strength_b)
        i = int(corr.argmax())
        matches.append({'time': round(t, 3), 'lag_ms': ((i+n//2) % n - n//2) / 8,
                        'correlation': round(float(corr[i]), 4)})
    return matches


def audit_video(path, *, expected_frames=None, source=None, audio_start=0., hold=8.,
                expected_size=None, expected_fps=None, require_audio=False):
    """Decode the video, detect long holds/black frames, optionally match the voice."""
    if not math.isfinite(hold) or hold <= 0 or not math.isfinite(audio_start) or audio_start < 0:
        raise ValueError('expected a positive hold and a nonnegative audio offset')
    path = Path(path).resolve(strict=True)
    info = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                               '-of', 'json', str(path)]))
    streams = {s['codec_type']: s for s in info['streams']}
    v = streams['video']
    fps, frames = Fraction(v['avg_frame_rate']), int(v['nb_frames'])
    seconds = frames / float(fps)
    size = v['width'], v['height']
    issues = []
    if expected_size and size != tuple(expected_size):
        issues.append(f'expected {expected_size}, got {size}')
    if expected_fps and fps != Fraction(str(expected_fps)):
        issues.append(f'expected {expected_fps} fps, got {fps}')
    if expected_frames is not None and frames != expected_frames:
        issues.append(f'expected {expected_frames} frames, got {frames}')
    args = ['ffmpeg', '-nostdin', '-nostats', '-hide_banner', '-xerror', '-i', str(path),
            '-vf', f'blackdetect=d=0.28:pix_th=0.04:pic_th=0.995,freezedetect=n=-56dB:d={hold}']
    if 'audio' in streams:
        args += ['-af', 'silencedetect=noise=-45dB:d=3,volumedetect']
        if abs(float(streams['audio']['duration']) - seconds) > max(1/float(fps), .025):
            issues.append('audio duration differs by more than a frame or AAC packet')
    result = subprocess.run(args + ['-progress', 'pipe:1', '-fps_mode', 'passthrough', '-f', 'null', '-'],
                            capture_output=True, text=True, check=True)
    scan = result.stderr
    counts = re.findall(r'^frame=(\d+)$', result.stdout, re.MULTILINE)
    decoded = int(counts[-1]) if counts and 'progress=end' in result.stdout else None
    if decoded != frames:
        issues.append(f'container declares {frames} frames, decoded {decoded}')
    issues += [line.rsplit('] ', 1)[-1] for line in scan.splitlines()
               if re.search(r'black_start:|silence_start:|freeze_start:', line)]
    matches = []
    if 'audio' not in streams and (source is not None or require_audio):
        issues.append('missing voice')
    elif source is not None:
        matches = _voice(path, Path(source).resolve(strict=True), audio_start, seconds)
        if len(matches) != 3 or any('error' in m or abs(m['lag_ms']) > 1000/float(fps)
                                    or m['correlation'] < .5 for m in matches):
            issues.append('voice offset, insufficient signal or low correlation')
    peaks = re.findall(r'max_volume: ([-\d.]+) dB', scan)
    return {'file': path.name, 'frames': frames, 'decoded': decoded, 'size': size, 'fps': str(fps), 'seconds': seconds,
            'voice': matches, 'peak_db': float(peaks[-1]) if peaks else None, 'issues': issues}
