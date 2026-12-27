"""Preflight trusted scene code and optionally export or audit a local video."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'animation_factory/src'))


def check_layout(scene, fps, stride, bottom):
    from animation_factory import Box, checks, media
    from animation_factory.model import metrics

    count = media.frame_count(scene.duration, fps)
    indices = set(range(0, count, stride)) | {count-1}
    indices.update(min(count-1, round(t*float(fps))) for t in scene.cues.values())
    report = checks.Report(scene.name)
    boundary = scene.height - bottom
    screen = Box(0, 0, scene.width, scene.height)
    for i in sorted(indices):
        c = scene.frame(float(i/fps))
        checks.inspect_frame(c, report)
        if not bottom:
            continue
        for op in c.ops:
            # Conservative projected bounds, including stroke and enclosing clips.
            if op.kind not in ('image', 'gradient') and not op.fill and not (op.stroke and op.width > 0):
                continue
            s = op.state
            label = op.tag or op.kind
            if op.kind == 'text':
                text, x, y, size, face = op.args
                l, t, r, b = metrics(face, size, text)[1]
                box = s.bounds(Box(x+l, y+t, r-l, b-t))
                label = text[:36]
            elif op.kind == 'circle':
                x, y, r = op.args
                box = s.bounds(Box(x-r, y-r, r*2, r*2))
            elif op.kind in ('line', 'polygon'):
                xs, ys = zip(*(s.point(x, y) for x, y in op.args[0]))
                box = Box(min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys))
            else:
                box = s.bounds(op.args[1 if op.kind == 'image' else 0])
            if op.stroke:
                box = box.inset(-op.width*s.scale/2)
            for clip, _ in s.clips:
                box = box.intersection(clip)
            box = box.intersection(screen)
            if box.w and box.h and box.bottom > boundary:
                report.add(checks.Issue('subtitle-area', label, round(c.t, 4),
                                        f'bottom <= {boundary}', f'{box.bottom:.2f}'))
    return report


def run(args):
    from animation_factory import checks, media
    from animation_factory.cli import _scene

    if args.render and (args.render.exists() or args.render.is_symlink()):
        raise FileExistsError(f'choose a new output: {args.render}')
    if args.movie and not args.movie.is_file():
        raise FileNotFoundError(args.movie)
    if args.audio and not args.audio.is_file():
        raise FileNotFoundError(args.audio)
    scene = _scene(args.script)
    bottom = round(scene.height/6) if args.bottom is None else args.bottom
    if not 0 <= bottom < scene.height:
        raise ValueError('bottom must be less than scene height and nonnegative')
    layout = check_layout(scene, args.fps, args.stride, bottom)
    report = layout.summary()
    report.update(bottom=bottom, stride=args.stride, examples=report['examples'][:5])
    print(json.dumps(report, ensure_ascii=False), flush=True)
    if layout.occurrences:
        return 1
    target = args.movie or args.render
    if not target:
        return 0
    if args.render:
        media.export(scene, target, fps=args.fps, audio=args.audio, audio_start=args.audio_start)
    audit = checks.audit_video(target, source=args.audio, audio_start=args.audio_start,
                               expected_frames=media.frame_count(scene.duration, args.fps),
                               expected_fps=args.fps, expected_size=(scene.width, scene.height))
    print(json.dumps(audit, ensure_ascii=False))
    return int(bool(audit['issues']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script', type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--render', type=Path)
    group.add_argument('--movie', type=Path)
    parser.add_argument('--fps', type=Fraction, default=Fraction(30))
    parser.add_argument('--stride', type=int, default=1)
    parser.add_argument('--bottom', type=int, help='reserved logical pixels, default: one sixth of height')
    parser.add_argument('--audio', type=Path)
    parser.add_argument('--audio-start', type=float, default=0.)
    args = parser.parse_args()
    if args.fps <= 0 or args.stride < 1:
        parser.error('fps and stride must be positive')
    if not 0 <= args.audio_start < float('inf') or (args.audio_start and not args.audio):
        parser.error('--audio-start needs --audio and a nonnegative finite time')
    if args.audio and not (args.render or args.movie):
        parser.error('audio checks require --render or --movie')
    try:
        return run(args)
    except (ImportError, OSError, LookupError, TypeError, ValueError, RuntimeError,
            subprocess.SubprocessError) as exc:
        parser.error(f'{type(exc).__name__}: {exc}')


if __name__ == '__main__':
    sys.exit(main())
