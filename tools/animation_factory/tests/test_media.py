"""Exercise the local encoders and decoders with disposable media only."""

from array import array
from dataclasses import replace
from fractions import Fraction
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import wave

from PIL import Image

from animation_factory.canvas import Canvas, Scene
from animation_factory.media import embed, export, frame_count, preview, video_frame
from animation_factory.model import Box
from animation_factory.video import _verify


def streams(path):
    data = subprocess.check_output(['ffprobe', '-v', 'error', '-count_frames', '-show_streams',
                                    '-of', 'json', path])
    return json.loads(data)['streams']


def audio_fixture(path):
    # The noise burst at [0.3, 0.4) distinguishes the source offset from scene time.
    with wave.open(str(path), 'wb') as wav:
        wav.setparams((1, 2, 44100, 0, 'NONE', ''))
        wav.writeframes(bytes(13230 * 2) + random.Random(7).randbytes(4410 * 2) + bytes(26460 * 2))


class MediaTest(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.output = self.root / 'clip with spaces.mp4'
        self.times = []

        def draw(c):
            self.times.append(c.t)
            c.background = '#ff0000' if c.t < .2 else '#0000ff'

        self.scene = Scene('shot', .5, draw, width=96, height=54)

    def test_time_and_size_validation(self):
        self.assertEqual(frame_count(.1 + .2), 9)
        self.assertEqual(frame_count(.1001, '30000/1001'), 3)
        self.assertEqual(frame_count(.101, Fraction(30000, 1001)), 4)
        self.assertEqual(frame_count(.001, 24), 1)
        for kwargs in ({'fps': 0}, {'fps': '1/0'}, {'fps': float('inf')}, {'size': (95, 54)},
                       {'size': (0, 0)}, {'start': -.1}, {'start': .2, 'end': .2}, {'end': .6},
                       {'audio_start': .1}, {'audio_start': -1}, {'cache_dir': self.root}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                export(self.scene, self.output, **kwargs)
        self.assertEqual(self.times, [])
        self.assertFalse(self.output.exists())

    def test_still_crop_and_preview(self):
        source = Image.new('RGB', (24, 12), 'red')
        source.paste('blue', (12, 0, 24, 12))
        path = self.root / 'source.png'
        source.save(path)
        box = Box(0, 0, 36, 36)
        c = Canvas()
        self.assertEqual(embed(c, source, box), Box(0, 9, 36, 18))
        self.assertEqual(embed(c, source, box, fit='cover'), box)
        self.assertEqual(c.ops[-1].args[0].size, (12, 12))
        for crop in (Box(-1, 0, 2, 2), Box(0, 0, 25, 12), Box(1.5, 0, 1, 1), Box(0, 0, 0, 0)):
            with self.subTest(crop=crop), self.assertRaises(ValueError):
                embed(c, source, box, crop=crop)

        def draw(canvas):
            embed(canvas, path, box, crop=Box(12, 0, 12, 12), tag='right')

        image = preview(replace(self.scene, draw=draw), .25, size=(48, 27))
        self.assertEqual(image.size, (48, 27))
        self.assertEqual(image.getpixel((8, 8)), (0, 0, 255))

    def test_silent_export_and_recording(self):
        self.assertEqual(export(self.scene, self.output, fps=10), self.output)
        self.assertEqual(self.times, [0, .1, .2, .3, .4])
        video, = streams(self.output)
        self.assertEqual((video['codec_name'], video['pix_fmt']), ('h264', 'yuv420p'))
        self.assertEqual(video['nb_read_frames'], '5')
        data = self.output.read_bytes()
        self.assertLess(data.index(b'moov'), data.index(b'mdat'))
        self.assertGreater(video_frame(self.output, .19).getpixel((10, 10))[0], 240)
        c = Canvas()
        embed(c, self.output, Box(0, 0, 32, 32), t=.49, crop=Box(0, 0, 20, 20))
        image = c.ops[-1].args[0]
        self.assertEqual(image.size, (20, 20))
        self.assertGreater(image.getpixel((10, 10))[2], 240)
        mkv = self.root / 'capture.mkv'
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', self.output,
                        '-c', 'copy', mkv], check=True)
        self.assertGreater(video_frame(mkv, .35).getpixel((10, 10))[2], 240)
        with self.assertRaises(ValueError):
            video_frame(self.output, .5)
        with self.assertRaisesRegex(ValueError, 'no audio'):
            export(self.scene, self.root / 'silent.mp4', audio=self.output)
        with self.assertRaisesRegex(RuntimeError, 'frames'):
            _verify(self.output, (96, 54), 10, 6, None)

    def test_partial_range_fractional_fps_and_audio_offset(self):
        source = self.root / 'source.wav'
        audio_fixture(source)
        export(self.scene, self.output, size=(64, 36), fps='30000/1001', start=.2,
               audio=source, audio_start=.1)
        self.assertEqual(len(self.times), 9)
        for i, t in enumerate(self.times):
            self.assertAlmostEqual(t, .2 + i * 1001 / 30000)
        video, audio = streams(self.output)
        self.assertEqual((video['width'], video['height']), (64, 36))
        self.assertEqual((video['avg_frame_rate'], video['nb_read_frames']), ('30000/1001', '9'))
        self.assertEqual((audio['codec_name'], audio['sample_rate']), ('aac', '48000'))
        self.assertAlmostEqual(float(audio['duration']), .3, delta=.002)
        samples = array('h', subprocess.check_output(['ffmpeg', '-v', 'error', '-i', self.output,
                                                      '-map', '0:a:0', '-f', 's16le', 'pipe:1']))
        if sys.byteorder != 'little':
            samples.byteswap()
        self.assertGreater(max(map(abs, samples[480:3840])), 1000)
        self.assertLess(max(map(abs, samples[7200:12000])), 100)
        with self.assertRaisesRegex(ValueError, 'audio ends'):
            export(self.scene, self.output, overwrite=True, audio=source, audio_start=.51)
        self.assertEqual(len(self.times), 9)

    def test_existing_output_and_inputs_are_safe_on_failure(self):
        self.output.write_bytes(b'original')
        alias = self.root / 'alias.mp4'
        os.link(self.output, alias)
        with self.assertRaises(FileExistsError):
            export(self.scene, self.output)
        for kwargs in ({'audio': self.output}, {'dependencies': (alias,)}):
            with self.assertRaisesRegex(ValueError, 'refusing'):
                export(self.scene, self.output, overwrite=True, **kwargs)

        def broken(c):
            if c.t > 0:
                raise ArithmeticError('draw failed')

        with self.assertRaisesRegex(ArithmeticError, 'draw failed'):
            export(replace(self.scene, draw=broken), self.output, overwrite=True)
        with self.assertRaisesRegex(RuntimeError, 'ffmpeg failed'):
            export(self.scene, self.output, overwrite=True, preset='invalid-preset')
        self.assertEqual(self.output.read_bytes(), b'original')
        self.assertEqual(set(self.root.iterdir()), {self.output, alias})
        export(self.scene, self.output, overwrite=True, fps=2)
        self.assertEqual(alias.read_bytes(), b'original')
        self.assertEqual(streams(self.output)[0]['nb_read_frames'], '1')

    def test_cache_tracks_bytes_version_and_settings(self):
        cache = self.root / 'cache'
        dep = self.root / 'content.txt'
        dep.write_bytes(b'first')
        stamp = dep.stat().st_mtime_ns

        def render(version='a', crf=16):
            export(self.scene, self.output, fps=2, overwrite=True, cache_dir=cache,
                   version=version, dependencies=(dep,), crf=crf)

        render()
        expected = self.output.read_bytes()
        self.output.write_bytes(b'modified outside exporter')
        render()
        self.assertEqual(self.times, [0])
        self.assertEqual(self.output.read_bytes(), expected)
        next(cache.glob('*/*.mp4')).write_bytes(b'truncated')
        render()
        self.assertEqual(len(self.times), 2)
        dep.write_bytes(b'other')
        os.utime(dep, ns=(stamp, stamp))
        render()
        render('b')
        render('b', 17)
        self.assertEqual(len(self.times), 5)


if __name__ == '__main__':
    unittest.main()
