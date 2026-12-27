"""Scene previews, local media placement and atomic MP4 exports."""

from __future__ import annotations

from fractions import Fraction
import hashlib
import math
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from .canvas import Canvas, Scene
from .model import Box
from .video import _check_audio, _crop, _encode, _number, _verify, video_frame

__all__ = ['embed', 'export', 'frame_count', 'preview', 'video_frame']


def embed(canvas: Canvas, source, box: Box, *, t=None, crop: Box | None = None,
          fit='contain', tag='') -> Box:
    """Place a PIL image or local image path. Pass t for a local video path.

    Crop in source pixels first. Contain centers the result, cover crops it
    to fill the destination, and stretch allows distortion. Return the drawn box.
    """
    if min(box.w, box.h) <= 0 or fit not in ('contain', 'cover', 'stretch'):
        raise ValueError('expected a positive box and fit=contain, cover or stretch')
    if t is not None:
        image = video_frame(source, t, crop=crop)
    elif isinstance(source, Image.Image):
        image = _crop(source, crop)
    else:
        with Image.open(source) as source_image:
            image = _crop(ImageOps.exif_transpose(source_image), crop)

    if fit == 'contain':
        scale = min(box.w / image.width, box.h / image.height)
        w, h = image.width * scale, image.height * scale
        box = Box(box.cx - w / 2, box.cy - h / 2, w, h)
    elif fit == 'cover':
        scale = min(image.width / box.w, image.height / box.h)
        w, h = max(1, round(box.w * scale)), max(1, round(box.h * scale))
        x, y = (image.width - w) // 2, (image.height - h) // 2
        image = image.crop((x, y, x + w, y + h))
    canvas.image(image, box, tag=tag)
    return box


def preview(scene: Scene, t=0., *, backend='pillow', size=None) -> Image.Image:
    """Render a single local instant without starting FFmpeg."""
    from .raster import rasterize

    return rasterize(scene.frame(t), backend=backend, size=size)


def _rate(fps) -> Fraction:
    rate = _number(fps, 'fps')
    if isinstance(fps, float):
        rate = rate.limit_denominator(1_000_000)
    if rate <= 0 or max(rate.numerator, rate.denominator) >= 2**31:
        raise ValueError('fps must be a positive FFmpeg rational')
    return rate


def frame_count(duration, fps=30) -> int:
    """Count frame starts in [0, duration), ignoring floating-point boundary noise."""
    count = _number(duration, 'duration') * _rate(fps)
    if count <= 0:
        raise ValueError('duration must be positive')
    return max(1, math.ceil(count - Fraction(1, 10**9)))


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _entry(root, version, scene, inputs, settings) -> Path:
    if not isinstance(version, str) or not version.strip():
        raise ValueError('cache_dir requires a nonempty version for draw code and external state')
    # Do not introspect or pickle callbacks. Closures and external state need
    # a caller-supplied version, optionally supplemented by source files.
    config = (1, version, scene.name, scene.duration, scene.width, scene.height,
              sorted(scene.cues.items()), scene.theme, scene.fonts, settings)
    key = hashlib.sha256(repr(config).encode())
    for path in dict.fromkeys(inputs):
        key.update(repr((str(path.resolve()), _digest(path))).encode())
    return Path(root) / key.hexdigest()


def _restore(entry: Path, target: Path) -> bool:
    for cached in entry.glob('*.mp4'):
        if cached.is_file() and not cached.is_symlink() and _digest(cached) == cached.stem:
            shutil.copyfile(cached, target)
            return True
    return False


def _store(entry: Path, source: Path) -> None:
    entry.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=entry) as tmp:
        cached = Path(tmp) / 'clip.mp4'
        shutil.copyfile(source, cached)
        os.replace(cached, entry / (_digest(source) + '.mp4'))


def export(scene: Scene, output, *, backend='pillow', size=None, fps=30, audio=None,
           audio_start=0., start=0., end=None, crf=16, preset='fast', overwrite=False,
           cache_dir=None, version=None, dependencies=()) -> Path:
    """Stream a scene or local [start, end) range into a verified H.264 MP4.

    Frame i samples start + i/fps. The scene's time zero maps to audio_start
    seconds into the first audio track. A partial last frame holds to the next
    frame boundary, without reading past the requested audio interval.

    Set overwrite=True to replace an existing output after verification. List
    all external source files in dependencies for protection and content hashing.
    With cache_dir, version must change when draw logic or any other unlisted
    state changes. Audio, font files and scene/export settings are tracked here.
    """
    output = Path(output)
    if output.suffix.lower() != '.mp4':
        raise ValueError('expected a .mp4 output path')
    size = (scene.width, scene.height) if size is None else tuple(size)
    if len(size) != 2 or any(not isinstance(n, int) or n <= 0 or n % 2 for n in size):
        raise ValueError('H.264 yuv420p requires two positive even dimensions')
    if not isinstance(crf, int) or not 0 <= crf <= 51:
        raise ValueError('crf must be an integer in [0, 51]')
    fps = _rate(fps)
    duration = _number(scene.duration, 'scene duration')
    start = _number(start, 'start')
    end = duration if end is None else _number(end, 'end')
    if not 0 <= start < end <= duration:
        raise ValueError('expected 0 <= start < end <= scene.duration')
    count = frame_count(end - start, fps)
    audio_start = _number(audio_start, 'audio_start')
    if audio_start < 0 or (audio is None and audio_start):
        raise ValueError('audio_start must be nonnegative and requires audio')
    audio = None if audio is None else Path(audio)
    inputs = [Path(face.path) for face in vars(scene.fonts).values()]
    inputs.extend(Path(dep) for dep in dependencies)
    if audio is not None:
        inputs.append(audio)
    if output.is_symlink() or output.exists():
        if not overwrite:
            raise FileExistsError(output)
        if output.is_symlink() or not output.is_file() or any(
                src.is_file() and src.samefile(output) for src in inputs):
            raise ValueError(f'refusing to replace input, link or non-file: {output}')
    if audio is not None:
        _check_audio(audio, audio_start + end)
    entry = None
    if cache_dir is not None:
        settings = (backend, size, fps, audio, audio_start, start, end, crf, preset)
        entry = _entry(cache_dir, version, scene, inputs, settings)

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        clip = Path(tmp) / 'clip.mp4'
        hit = entry is not None and _restore(entry, clip)
        if not hit:
            frames = (preview(scene, float(start + i / fps), backend=backend, size=size)
                      for i in range(count))
            _encode(clip, frames, size=size, fps=fps, audio=audio, offset=audio_start + start,
                    duration=end - start, crf=crf, preset=preset)
        _verify(clip, size, fps, count, end - start if audio is not None else None)
        if entry is not None and not hit:
            _store(entry, clip)
        if overwrite:
            os.replace(clip, output)
        else:
            # Atomic no-clobber even if another exporter published during encoding.
            os.link(clip, output)
    return output
