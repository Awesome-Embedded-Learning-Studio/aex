"""Failure paths for clipping, sparse voice verification and decoder evidence."""

import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from animation_factory import Box, Canvas, Scene
from animation_factory.checks import audit_video, check_scene
from animation_factory.editing import Edit, Shot
from animation_factory.motion import Timeline, state


class AuditTest(unittest.TestCase):
    def test_clip_does_not_destroy_original_coordinates(self):
        def draw(c):
            with c.group(clip=Box(100,100,120,120)):
                c.mark('focus', Box(400,400,10,10))
                c.text('off screen', 410, 410, tag='crop')
        scene = Edit([Shot('first','take',0,.1)]).compose('clip', {'first':draw})
        self.assertEqual(scene.frame(0).targets['focus'].x,400)
        self.assertEqual(check_scene(scene).occurrences,3)

    def test_radius_and_opacity(self):
        def draw(c):
            with c.group(clip=Box(0,0,400,400), radius=200):
                c.text('A',10,22,28)
                c.mark('focus',Box(5,5,20,20))
                c.text('B',200,200,28)
                c.mark('visible',Box(170,170,60,60))
            with c.group(opacity=0):
                c.mark('transparent', Box(250,250,100,100))
        s = Scene('round',.1,draw)
        r = check_scene(s, required=iter(('visible','transparent')))
        self.assertEqual(r.occurrences,9)
        self.assertEqual(set(r.examples),{('bounds','A'),('focus','focus'),('focus','transparent')})

    def test_clock_boundaries(self):
        cues = {'show':.1+.2}
        plan = Timeline(cues).add(state('on', True), at='show').compile()
        for i in (8,9,10):
            c = Canvas(i/30, cues=cues)
            self.assertEqual(c.at('show')>=0, plan.value('on',i/30,False))
        self.assertEqual(Canvas(.3,cues=cues).at('show'),0.)

    def _probe(self, audio=False, decoded=90):
        data = [{'codec_type':'video','avg_frame_rate':'30/1','nb_frames':'90',
                 'width':1920,'height':1080}]
        if audio:
            data.append({'codec_type':'audio','duration':'3'})
        progress = SimpleNamespace(stdout=f'frame={decoded}\nprogress=end\n',stderr='')
        for target, result in (('check_output',json.dumps({'streams':data})),('run',progress)):
            mocked = patch('animation_factory.checks.subprocess.'+target,return_value=result)
            mocked.start()
            self.addCleanup(mocked.stop)
        return Path(__file__)

    def test_metadata_is_not_decoding(self):
        result = audit_video(self._probe(decoded=60),expected_frames=90,require_audio=True)
        self.assertEqual(result['decoded'],60)
        self.assertIn('missing voice',result['issues'])
        self.assertIn('container declares 90 frames, decoded 60',result['issues'])

    def test_missing_audio_must_not_pass_as_a_good_match(self):
        data = np.random.default_rng(7).normal(size=6720)
        silent = np.zeros_like(data)
        path = self._probe(audio=True)
        with patch('animation_factory.checks._audio',side_effect=[data,data,data,silent,silent,silent]):
            report = audit_video(path,source=path)
        self.assertTrue(report['issues'])
        self.assertEqual(report['voice'][0]['lag_ms'],0)
        self.assertEqual(report['voice'][1]['error'],'missing output voice')
        self.assertEqual(report['voice'][2]['error'],'silent source')
