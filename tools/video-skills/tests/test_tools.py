"""Run with python3 -B -m unittest discover -s tools/video-skills/tests."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
RESUME = ROOT/'aex-video-start/scripts/resume.py'
REVIEW = ROOT/'aex-video-check/scripts/review.py'


class SkillTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def call(self, *args, code=0):
        proc = subprocess.run([sys.executable, '-B', *args], cwd=self.folder, capture_output=True,
                              text=True, timeout=30)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        return [json.loads(line) for line in proc.stdout.splitlines()]

    def test_inventory_does_not_run_scene_or_walk_cache(self):
        (self.folder/'bad.py').write_text('raise RuntimeError("not a trusted scene")\n')
        (self.folder/'cache').mkdir()
        (self.folder/'cache/old.mp4').touch()
        (self.folder/'one.audit.json').write_text('{"review":[],"frames":42,"private":"omitted"}')
        result, = self.call(RESUME, self.folder)
        self.assertEqual(result['files'], [{'name':'bad.py'},
                         {'name':'one.audit.json', 'history':{'frames':42, 'review':0}}])
        self.assertIn('skia-python', result['environment']['optional'])

    def test_half_open_cuts_and_subframe_source(self):
        path = self.folder/'edit.json'
        shots = [{'name':'a','take':'one','start':1,'end':1.01},
                 {'name':'b','take':'two','start':4,'end':5,'cues':{'read':4.2}}]
        path.write_text(json.dumps({'fps':30,'shots':shots}))
        pos = self.call(RESUME,'--edit',path,'--at','.03')[0]['position']
        self.assertEqual((pos['shot'],pos['source'],pos['at'],pos['requested']), ('a',1,0,.03))
        pos = self.call(RESUME,'--edit',path,'--at','.04')[0]['position']
        self.assertEqual((pos['shot'],pos['source'],pos['source_cues']), ('b',4,{'read':4.2}))
        path.write_text(json.dumps({'fps':'30/0','shots':shots}))
        self.call(RESUME,'--edit',path,'--at','0',code=2)
        cuts = [{'name':'a','take':'one','start':0,'source':2,'end':3},
                {'name':'b','take':'two','start':1,'source':8.4,'end':9.4}]
        path.write_text(json.dumps({'cuts':cuts}))
        pos = self.call(RESUME,'--edit',path,'--at','1')[0]['position']
        self.assertEqual((pos['shot'],pos['previous'],pos['source']),('b','a',8.4))
        self.call(RESUME,'--edit',path,'--at','2',code=2)

    def test_subtitle_region_blocks_before_export(self):
        path = self.folder/'clip.py'
        output = self.folder/'movie.mp4'
        source = ('from animation_factory import Box, Scene\n'
                  'def draw(c):\n'
                  '    c.rect(Box(20,915,50,95))\n'
                  '    with c.group(y=200):\n'
                  '        c.rect(Box(20,725,80,50), c.theme.red)\n'
                  'scene = Scene("bounds", .1, draw)\n')
        path.write_text(source)
        layout, = self.call(REVIEW,path,'--render',output,code=1)
        self.assertEqual(layout['occurrences'],3)
        self.assertEqual(layout['examples'][0]['kind'],'subtitle-area')
        self.assertFalse(output.exists())
        path.write_text(source.replace('y=200','y=0'))
        ok, = self.call(REVIEW,path)
        self.assertEqual(ok['occurrences'],0)
        output.write_bytes(b'original')
        self.call(REVIEW,path,'--render',output,code=2)
        self.assertEqual(output.read_bytes(),b'original')

    def test_starter_template(self):
        report, = self.call(REVIEW,ROOT/'aex-video-motion/assets/message.py')
        self.assertEqual((report['frames'],report['occurrences']), (180,0))


if __name__ == '__main__':
    unittest.main()
