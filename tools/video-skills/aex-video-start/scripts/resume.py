"""Read-only, bounded inventory. Never import scenes or dump transcripts."""

import argparse
from bisect import bisect_right
from decimal import Decimal, InvalidOperation
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import shutil
import subprocess
import sys


MEDIA = {'.m4a', '.flac', '.wav', '.mp3', '.ogg', '.mp4', '.mkv', '.mov', '.webm'}
RECORDS = {'.py', '.json', '.srt', '.vtt', '.md', '.txt', '.log', '.yaml', '.yml'}
SKIP = {'__pycache__', 'node_modules', 'cache', 'parts', 'build', 'venv'}


def environment():
    result = {'python': sys.version.split()[0]}
    for package in ('Pillow', 'numpy', 'skia-python'):
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    for tool in ('ffmpeg', 'ffprobe', 'fc-match'):
        result[tool] = bool(shutil.which(tool))
    result['optional'] = {'skia-python': result.pop('skia-python'), 'fc-match': result.pop('fc-match')}
    result['factory_source'] = (Path(__file__).resolve().parents[3] /
                                'animation_factory/src/animation_factory/effects.py').is_file()
    return result


def media_info(path):
    if not shutil.which('ffprobe'):
        return {'error': 'missing ffprobe'}
    cmd = ['ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-show_entries',
           'format=duration:stream=codec_type,width,height,avg_frame_rate,sample_rate',
           '-of', 'json', str(path.resolve())]
    data = json.loads(subprocess.check_output(cmd, stderr=subprocess.PIPE, timeout=8))
    duration = data.get('format', {}).get('duration')
    streams = data.get('streams', [])
    return {'seconds': round(float(duration), 3) if duration else None,
            'video': [f"{s.get('width')}x{s.get('height')}@{s.get('avg_frame_rate')}"
                      for s in streams if s.get('codec_type') == 'video'][:3],
            'audio_hz': [s.get('sample_rate') for s in streams if s.get('codec_type') == 'audio'][:3]}


def summary(path):
    if path.suffix.lower() in MEDIA:
        return media_info(path)
    if not (path.name.endswith(('.edit.json', '.check.json', '.audit.json')) or path.name == 'episode.json'):
        return {}
    if path.stat().st_size > 2_000_000:
        return {'summary': 'not read: over 2 MB'}
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('expected an object')
    details = {k: data[k] for k in ('frames', 'seconds', 'fps', 'decoded', 'lufs')
               if isinstance(data.get(k), (int, float, str)) and len(str(data[k])) < 40}
    for key in ('shots', 'cuts', 'takes', 'issues', 'review'):
        if isinstance(data.get(key), list):
            details[key] = len(data[key])
    return {'history': details}


def files(folder, depth=0):
    for path in sorted(folder.iterdir(), key=lambda p: (p.is_dir(), p.name)):
        if path.name.startswith('.') or path.is_symlink() or path.name in SKIP:
            continue
        if path.is_dir() and depth < 2:
            yield from files(path, depth+1)
        elif path.is_file() and path.suffix.lower() in MEDIA | RECORDS:
            yield path


def position(path, seconds):
    """Resolve an explicit output time in a source edit, without running a scene."""
    if path.stat().st_size > 2_000_000:
        raise ValueError('edit exceeds 2 MB')
    data = json.loads(path.read_text(encoding='utf-8'), parse_float=Decimal)
    t = Decimal(seconds)
    if not t.is_finite() or t < 0:
        raise ValueError('--at must be nonnegative finite seconds')
    timeline = []
    if isinstance(data, dict) and 'cuts' in data:
        # A production sidecar stores explicit output positions and source ranges.
        for row in data['cuts']:
            start = Decimal(row['start'])
            src, end = Decimal(row['source']), Decimal(row['end'])
            timeline.append((start, start+end-src, row['name'], row['take'], src, {}))
    elif isinstance(data, dict) and 'shots' in data:
        # Match Edit's per-shot ceil rounding; no factory import needed here.
        from fractions import Fraction
        from math import ceil
        try:
            fps = Fraction(str(data.get('fps', 30)))
        except (ZeroDivisionError, ValueError) as exc:
            raise ValueError('expected a positive fps with nonzero denominator') from exc
        if fps <= 0:
            raise ValueError('expected positive fps')
        frame = 0
        # A fraction of the last frame is still that same frame. Never seek
        # into the gap between the source end and the next output frame.
        t = (Fraction(t)*fps // 1) / fps
        for row in data['shots']:
            src, end = Fraction(row['start']), Fraction(row['end'])
            first = frame
            frame += ceil((end-src)*fps)
            timeline.append((first/fps, frame/fps, row['name'], row['take'], src, row.get('cues', {})))
    else:
        raise ValueError('expected Edit shots or an exported cuts sidecar')
    if not timeline or any(a < 0 or b <= a or src < 0 or (i and timeline[i-1][1] != a)
                           for i, (a, b, _, _, src, _) in enumerate(timeline)):
        raise ValueError('expected ordered, contiguous positive shot ranges')
    index = bisect_right([row[0] for row in timeline], t) - 1
    if index < 0 or t >= timeline[index][1]:
        raise ValueError('time outside the half-open video interval')
    first, end, shot, take, src, cues = timeline[index]
    return dict(shot=shot, take=take, requested=float(seconds), at=float(t),
                output=[float(first), float(end)], local=float(t-first),
                source=float(src+t-first), previous=timeline[index-1][2] if index else None,
                next=timeline[index+1][2] if index+1 < len(timeline) else None,
                source_cues={k: float(v) for k, v in list(cues.items())[:16]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path, nargs='?')
    parser.add_argument('--limit', type=int, default=24)
    parser.add_argument('--edit', type=Path, help='explicit shots or cuts JSON')
    parser.add_argument('--at', help='output time in seconds, paired with --edit')
    args = parser.parse_args()
    if not 1 <= args.limit <= 100:
        parser.error('--limit must be 1..100')
    report = {'environment': environment()}
    if (args.edit is None) != (args.at is None):
        parser.error('pass --edit and --at together')
    if args.edit:
        try:
            report['position'] = position(args.edit, args.at)
        except (OSError, KeyError, AttributeError, ValueError, TypeError, InvalidOperation) as exc:
            parser.error(f'cannot locate shot: {exc}')
    if args.project:
        if not args.project.is_dir():
            parser.error(f'not a directory: {args.project}')
        report.update(files=[], truncated=False)
        for path in files(args.project):
            if len(report['files']) == args.limit:
                report['truncated'] = True
                break
            item = {'name': str(path.relative_to(args.project))}
            try:
                item.update(summary(path))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                item['error'] = type(exc).__name__
            report['files'].append(item)
    print(json.dumps(report, ensure_ascii=False))
    return int(any('error' in row for row in report.get('files', [])))


if __name__ == '__main__':
    sys.exit(main())
