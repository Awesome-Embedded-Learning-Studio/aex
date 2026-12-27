"""Local FFmpeg/ffprobe operations for the media API."""

from __future__ import annotations

from fractions import Fraction
from io import BytesIO
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryFile
from typing import Iterable

from PIL import Image

__all__ = ['video_frame']


def _number(value, label: str) -> Fraction:
    try:
        return Fraction(str(value))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f'invalid {label}: {value}') from exc


def _run(*args) -> bytes:
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True)
    if result.returncode:
        raise RuntimeError(f'{args[0]} failed: {result.stderr.decode(errors="replace").strip()}')
    return result.stdout


def _streams(path: Path) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError(path)
    fields = ('codec_type,codec_name,sample_rate,avg_frame_rate,r_frame_rate,width,height,'
                'nb_frames,duration,duration_ts,time_base:stream_tags=DURATION')
    data = _run('ffprobe', '-v', 'error', '-of', 'json', '-show_entries',
                'stream=' + fields, path.absolute())
    return json.loads(data)['streams']


def _track(path: Path, kind: str) -> dict:
    for stream in _streams(path):
        if stream['codec_type'] == kind:
            return stream
    raise ValueError(f'{path} has no {kind} stream')


def _duration(stream: dict) -> Fraction:
    if 'duration_ts' in stream:
        return int(stream['duration_ts']) * Fraction(stream['time_base'])
    if 'duration' in stream:
        return Fraction(stream['duration'])
    stamp = stream.get('tags', {}).get('DURATION')
    if stamp:
        hours, minutes, seconds = stamp.split(':')
        return int(hours) * 3600 + int(minutes) * 60 + Fraction(seconds)
    raise ValueError(f'unknown {stream["codec_type"]} stream duration')


def _check_audio(path: Path, until: Fraction) -> None:
    stream = _track(path, 'audio')
    duration = _duration(stream)
    if until > duration + Fraction(1, 2 * int(stream['sample_rate'])):
        raise ValueError(f'audio ends at {float(duration):.6f}s, requested {float(until):.6f}s')


def _crop(image: Image.Image, crop) -> Image.Image:
    if crop is None:
        return image
    edges = crop.x, crop.y, crop.right, crop.bottom
    if (min(crop.x, crop.y) < 0 or min(crop.w, crop.h) <= 0 or
            crop.right > image.width or crop.bottom > image.height or
            not all(int(v) == v for v in edges)):
        raise ValueError('crop must use whole pixels inside the source image')
    return image.crop(edges)


def video_frame(path, t=0., *, crop=None) -> Image.Image:
    """Extract one RGB frame, optionally cropping a Box in source pixels.

    For constant frame rates, return the frame containing t. For variable
    rates, request the first frame at or after t from FFmpeg.
    """
    path = Path(path)
    t = _number(t, 'video time')
    video = _track(path, 'video')
    if t < 0 or t >= _duration(video):
        raise ValueError('video time outside source')
    rate = video.get('avg_frame_rate')
    if rate and rate != '0/0' and rate == video.get('r_frame_rate'):
        fps = Fraction(rate)
        t = math.floor(t * fps + Fraction(1, 10**9)) / fps
    data = _run('ffmpeg', '-v', 'error', '-nostdin', '-ss', f'{float(t):.6f}', '-i',
                path.absolute(), '-map', '0:v:0', '-frames:v', '1', '-c:v', 'ppm',
                '-f', 'image2pipe', 'pipe:1')
    if not data:
        raise ValueError(f'no video frame at {float(t):.6f}s')
    with Image.open(BytesIO(data)) as source:
        return _crop(source.convert('RGB'), crop)


def _encode(path: Path, frames: Iterable[Image.Image], *, size, fps, audio, offset,
            duration, crf, preset) -> None:
    cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-f', 'rawvideo',
           '-pix_fmt', 'rgb24', '-video_size', f'{size[0]}x{size[1]}',
           '-framerate', str(fps), '-i', 'pipe:0']
    if audio is not None:
        cmd += ['-ss', f'{float(offset):.6f}', '-t', f'{float(duration):.6f}',
                '-i', audio.absolute(), '-map', '0:v:0', '-map', '1:a:0',
                '-c:a', 'aac', '-ar', '48000', '-b:a', '192k']
    cmd += ['-c:v', 'libx264', '-crf', str(crf), '-preset', preset, '-pix_fmt', 'yuv420p',
            '-movflags', '+faststart', '-f', 'mp4', path.absolute()]

    # Stderr must drain even while FFmpeg blocks the producer on stdin.
    with TemporaryFile() as log, subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log) as proc:
        try:
            with proc.stdin as pipe:
                for frame in frames:
                    if frame.size != size or frame.mode != 'RGB':
                        raise ValueError(f'expected RGB frame of size {size}')
                    pipe.write(frame.tobytes())
            proc.wait()
        except BrokenPipeError:
            if proc.wait() == 0:
                raise
        except BaseException:
            proc.kill()
            raise
        if proc.returncode:
            log.seek(max(0, log.tell() - 8192))
            raise RuntimeError(f'ffmpeg failed: {log.read().decode(errors="replace").strip()}')


def _verify(path: Path, size, fps, count, audio_duration) -> None:
    streams = _streams(path)
    video = [s for s in streams if s['codec_type'] == 'video']
    audio = [s for s in streams if s['codec_type'] == 'audio']
    if (len(video) != 1 or video[0]['codec_name'] != 'h264' or
            (video[0]['width'], video[0]['height']) != size or
            int(video[0].get('nb_frames', 0)) != count or
            Fraction(video[0]['avg_frame_rate']) != fps):
        raise RuntimeError(f'expected {count} H.264 frames at {fps} fps, got {video}')
    if audio_duration is None:
        if audio:
            raise RuntimeError('unexpected audio stream')
    elif (len(audio) != 1 or audio[0]['codec_name'] != 'aac' or
          audio[0]['sample_rate'] != '48000' or
          abs(_duration(audio[0]) - audio_duration) > Fraction(2, 1000)):
        raise RuntimeError(f'expected {float(audio_duration):.6f}s AAC at 48 kHz, got {audio}')
