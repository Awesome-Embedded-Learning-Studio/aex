from dataclasses import replace
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest

from animation_factory import Box, Canvas, Scene, Theme
from animation_factory.annotations import (
    Path as Stroke, arrow, bracket, connect, highlight, ring, shadow, spotlight, underline,
)
from animation_factory.checks import Report, check_scene, contrast, inspect_frame
from animation_factory.cli import _scene, catalog
from animation_factory.editing import Edit, Shot
from animation_factory.presentation import Series, arc, bars, plot
from animation_factory.raster import rasterize


class CoreTest(unittest.TestCase):
    def test_cuts_and_source_times(self):
        shots = [{'name':'a', 'take':'first', 'start':1.3, 'end':1.6},
                 {'name':'b', 'take':'second', 'start':500, 'end':501, 'cues':{'hit':500.1}}]
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / 'cuts.json'
            f.write_text(json.dumps({'shots': shots, 'fps':'30000/1001'}))
            cuts = Edit.load(f)
        self.assertEqual(cuts.frames, 39)
        at = cuts.locate(9)
        self.assertEqual((at.source, at.local, at.output), (500, 0, Fraction(3003, 10000)))
        self.assertEqual(cuts.locate(8).shot.name, 'a')
        self.assertEqual(at.shot.scene(lambda c: None).cues, {'hit':.1})
        with self.assertRaises(IndexError):
            cuts.locate(39)
        with self.assertRaises(ValueError):
            Edit([at.shot, at.shot])
        with self.assertRaises(ValueError):
            Shot('bad', 's', 1, 2, {'x':2})

    def test_bad_cues_and_progress(self):
        with self.assertRaises(ValueError):
            Scene('test', 1, lambda c: None, {'x': 1.01})
        c = Canvas(.5, cues={'go': .3})
        self.assertAlmostEqual(c.progress('go', .4), .5)
        with self.assertRaises(KeyError):
            c.at('missing')
        with self.assertRaises(ValueError):
            c.progress(0, 0)
        self.assertEqual(check_scene(Scene('t', .101, lambda c: None), fps='30000/1001').frames, 4)

    def test_connections_and_state_restore(self):
        c = Canvas()
        with c.group(x=20, y=40, scale=2, theme=replace(Theme(), ink='#ff0000')):
            c.mark('source', Box(0,0,100,50))
            self.assertEqual(c.theme.ink, '#ff0000')
        self.assertEqual(c.targets['source'], Box(20,40,200,100))
        self.assertEqual(c.theme, Theme())
        with self.assertRaisesRegex(ValueError, 'no target'):
            connect(c, 'source', 'target')
        c.mark('target', Box(500, 25, 100, 100))
        self.assertEqual(connect(c, 'source', 'target', dangling=True), (500,75))
        self.assertEqual(sum(op.tag == 'dangling' for op in c.ops), 2)
        with self.assertRaises(ValueError):
            c.mark('source', Box(1,1,1,1))

    def test_marks_and_geometry(self):
        c = Canvas(width=240, height=160)
        b = Box(30,30,140,60)
        path = Stroke(((0,0), (0,0), (0,2), (2,2)))
        self.assertEqual(path.at(.75), (1,2))
        self.assertEqual(arrow(c, b.center, b.center), b.center)
        underline(c, b, 0)
        self.assertFalse(c.ops)
        shadow(c, b)
        ring(c, b, .3)
        bracket(c, b)
        highlight(c, b)
        spotlight(c, b)
        arc(c, b, .5)
        self.assertEqual(rasterize(c).size, (240,160))
        tips = plot(c, b, [Series([0, 1, 0])], progress=.25)
        self.assertEqual(tips, (b.anchor(.25,.5),))
        self.assertEqual(bars(c, b, [('x', 0)])[0].w, 0)
        with self.assertRaises(ValueError):
            plot(c, b, [Series([float('nan'),0])])

    def test_diagnostics_are_actionable(self):
        c = Canvas(.5)
        c.text('left', -10, 30)
        c.text('tiny', 300, 30, 12)
        c.text('same', 300, 70, color=c.background)
        c.text('overlap', 300, 70)
        c.rect(Box(230, 5, 500, 200), c.theme.bg)
        c.text('deliberate', -20, 380, tag='crop')
        report = inspect_frame(c, Report('fail'), required=['focus'])
        kinds = {i.kind for i in report.examples.values()}
        self.assertEqual(kinds, {'bounds', 'size', 'focus', 'contrast', 'overlap', 'covered'})
        self.assertEqual(contrast('#ffffff', '#000000'), 21)
        self.assertNotIn('deliberate', str(report.summary()))

    def test_public_examples_and_catalog(self):
        entries = catalog()
        self.assertIn('motion.Camera.focus', entries)
        self.assertIn('widgets.pointer', entries)
        self.assertIn('diagrams.pointer', entries)
        root = Path(__file__).resolve().parents[1] / 'examples'
        for filename in ('signal.py', 'diff.py', 'selection.py'):
            with self.subTest(filename=filename):
                scene = _scene(root / filename)
                report = check_scene(scene, fps=30)
                self.assertFalse(report.occurrences, report.summary())
                a, b = scene.frame(scene.duration*.8), scene.frame(0)
                self.assertNotEqual(a.ops,b.ops)
                self.assertEqual(a.ops,scene.frame(scene.duration*.8).ops)
