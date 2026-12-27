"""Query installed APIs or render a scene from a trusted Python script."""

import argparse
from fractions import Fraction
import importlib
import inspect
import json
from pathlib import Path
import runpy
import subprocess
import sys

from .canvas import Scene
from .checks import audit_video, check_scene


def catalog(query=''):
    """Return the callable API with actual signatures and documentation."""
    result = {}
    for mod in ('', 'annotations', 'motion', 'effects', 'relations', 'layout', 'widgets', 'diagrams', 'code',
                'editing', 'presentation', 'media', 'checks', 'raster'):
        module = importlib.import_module(__package__ + ('.' + mod if mod else ''))
        names = ('rasterize',) if mod == 'raster' else module.__all__
        for name in names:
            obj = getattr(module, name)
            path = f'{mod}.{name}' if mod else name
            items = [(path, obj)]
            if inspect.isclass(obj):
                items += [(f'{path}.{n}', getattr(obj, n)) for n in vars(obj)
                          if not n.startswith('_') and callable(getattr(obj, n))]
            for key, item in items:
                if query.lower() not in key.lower():
                    continue
                try:
                    signature = str(inspect.signature(item))
                except (TypeError, ValueError):
                    signature = str(item)
                result[key] = {'signature': signature, 'doc': inspect.getdoc(item) or ''}
    return result


def _scene(path):
    script = Path(path).resolve(strict=True)
    if script.suffix != '.py':
        raise ValueError('expected a trusted .py scene script')
    sys.path.insert(0, str(script.parent))
    try:
        scene = runpy.run_path(str(script)).get('scene')
    finally:
        sys.path.pop(0)
    if not isinstance(scene, Scene):
        raise ValueError(f'{script.name}: define a module-level Scene named scene')
    return scene


def _size(value):
    w, h = map(int, value.lower().split('x'))
    if min(w, h) <= 0:
        raise ValueError('dimensions must be positive')
    return w, h


def main(argv=None):
    parser = argparse.ArgumentParser(prog='animation-factory', description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    ls = subs.add_parser('catalog', help='search API names and signatures')
    ls.add_argument('query', nargs='?', default='')
    ls.add_argument('--json', action='store_true')
    audit = subs.add_parser('audit', help='decode and inspect a rendered MP4')
    audit.add_argument('file', type=Path)
    audit.add_argument('--audio', type=Path)
    audit.add_argument('--audio-start', type=float, default=0.)
    for cmd in ('check', 'frame', 'render'):
        p = subs.add_parser(cmd)
        p.add_argument('script', type=Path, help='trusted Python file defining scene')
        if cmd != 'frame':
            p.add_argument('--fps', type=Fraction, default=30)
        if cmd == 'check':
            p.add_argument('--stride', type=int, default=1)
            continue
        p.add_argument('output', type=Path)
        p.add_argument('--backend', choices=['pillow', 'skia'], default='pillow')
        p.add_argument('--size', type=_size, metavar='WIDTHxHEIGHT')
        if cmd == 'frame':
            p.add_argument('--at', type=float, default=0.)
        else:
            p.add_argument('--audio', type=Path)
            p.add_argument('--audio-start', type=float, default=0.)
            p.add_argument('--start', type=float, default=0.)
            p.add_argument('--end', type=float)
    args = parser.parse_args(argv)
    try:
        if args.command == 'catalog':
            entries = catalog(args.query)
            if args.json:
                print(json.dumps(entries, ensure_ascii=False, indent=2))
            else:
                for name, entry in entries.items():
                    print(name + entry['signature'])
                    if entry['doc']:
                        print('   ', entry['doc'].splitlines()[0])
            return 0 if entries else 1
        if args.command == 'audit':
            report = audit_video(args.file, source=args.audio, audio_start=args.audio_start)
            print(json.dumps(report, ensure_ascii=False))
            return int(bool(report['issues']))
        scene = _scene(args.script)
        if args.command == 'check':
            report = check_scene(scene, fps=args.fps, stride=args.stride)
            print(json.dumps(report.summary(), ensure_ascii=False))
            return int(bool(report.occurrences))
        from .media import export, preview
        if args.command == 'frame':
            image = preview(scene, args.at, backend=args.backend, size=args.size)
            args.output.parent.mkdir(exist_ok=True, parents=True)
            with args.output.open('xb') as stream:
                image.save(stream, format='PNG')
        else:
            export(scene, args.output, backend=args.backend, size=args.size, fps=args.fps,
                   audio=args.audio, audio_start=args.audio_start, start=args.start, end=args.end)
        print(args.output)
        return 0
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f'{args.command}: {exc}\n')
