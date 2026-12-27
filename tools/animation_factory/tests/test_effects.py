import unittest
from pathlib import Path

from animation_factory import Box, Canvas
from animation_factory.annotations import Path as Stroke
from animation_factory.checks import check_scene
from animation_factory.cli import _scene, catalog
from animation_factory.effects import (morph_box, move_focus, packet, ripple,
                                       rolling_number, route, trace)
from animation_factory.relations import Link, Relations


class EffectsTest(unittest.TestCase):
    def test_motion_follows_new_layout_and_world_marks(self):
        a, b = Box(10, 20, 20, 20), Box(100, 10, 40, 40)
        self.assertEqual(morph_box(a, b, -1), a)
        self.assertEqual(morph_box(a, b, 2), b)
        c = Canvas()
        focus = move_focus(c, a, b, .5, bend=30, mark='focus')
        self.assertEqual(focus, Box(55, 45, 30, 30))
        self.assertEqual(c.targets['focus'], focus)
        with c.group(x=143, y=62, scale=.7, angle=32):
            path = route(c, 'focus', b)
            self.assertEqual(path.at(1), b.anchor(0, .5))
            for actual, wanted in zip(c.state.point(*path.at(0)), focus.anchor(1, .5)):
                self.assertAlmostEqual(actual, wanted)
        with self.assertRaisesRegex(ValueError, 'missing'):
            route(c, 'missing', b)

    def test_single_path_for_ink_marker_and_retraction(self):
        c = Canvas()
        path = route(c, (10, 10), (210, 10), bend=45)
        self.assertAlmostEqual(path.at(.5)[1], 55)
        self.assertEqual(trace(c, path, .37), packet(c, path, .37))
        self.assertEqual(trace(c, path, release=.4), packet(c, path, .4, reverse=True))
        c = Canvas()
        for p in (0., 1.):
            ripple(c, (40, 70), p)
            packet(c, path, p)
        trace(c, path, release=1)
        trace(c, Stroke(((1, 1), (1, 1))))
        self.assertEqual(c.ops, [])
        with self.assertRaises(ValueError):
            trace(c, path, float('nan'))
        with self.assertRaises(ValueError):
            packet(c, path, .5, radius=0)

    def test_roll_has_clean_endpoints_and_clips_in_between(self):
        box = Box(64, 24, 132, 90)
        for p, labels in [(0, ['100']), (.5, ['100', '99']), (1, ['99'])]:
            c = Canvas()
            rolling_number(c, box, 100, 99, p)
            self.assertEqual([op.args[0] for op in c.ops], labels)
            self.assertTrue(all(op.state.clips[-1][0] == box for op in c.ops))
        with self.assertRaises(ValueError):
            rolling_number(Canvas(), box, 1.5, 3, .4)

    def test_sample_is_seekable_and_keeps_focus_visible(self):
        self.assertIn('effects.move_focus', catalog())
        self.assertIn('relations.Relations.roll', catalog())
        scene = _scene(Path(__file__).resolve().parents[1]/'examples'/'relay.py')
        report = check_scene(scene, safe=38, min_font=26)
        self.assertEqual(report.occurrences, 0, report.summary())
        f = scene.frame(12.6)
        self.assertIn('focus', f.targets)
        self.assertIn('无效', [op.args[0] for op in f.ops if op.kind == 'text'])
        self.assertIn('dialog', scene.frame(8).targets)
        self.assertNotIn('dialog', f.targets)
        self.assertEqual(f.ops, scene.frame(12.6).ops)


class RelationsTest(unittest.TestCase):
    def test_counts_are_derived_not_accumulated(self):
        links = Relations([Link('callback', 'object', 2, 6), Link('ui', 'object', 0, 3)])
        for t, n in [(0, 1), (6, 0), (2, 2), (3, 1), (2.3, 2), (8, 0)]:
            self.assertEqual(links.count('object', t), n)
            self.assertEqual(sum(link.active(t) for link in links.links), n)
        self.assertEqual(links.roll('object', 0), (1, 1, 1.))
        self.assertEqual(links.roll('object', 2.5, 3), (1, 2, .5))
        self.assertEqual(links.roll('object', 6), (1, 0, 0.))
        with self.assertRaises(KeyError):
            links.count('typo', 0)

    def test_instant_transfer_has_no_spurious_zero(self):
        graph = Relations([Link('a', 'o', 0, .1+.2), Link('b', 'o', .3)])
        self.assertEqual(graph.roll('o', .3), (1, 1, 1.))
        with self.assertRaises(ValueError):
            Relations([Link('a', 'o', 2, 6), Link('a', 'o', 4)])
        for end in (0, .1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                Link('a', 'o', .1, end)

    def test_missing_marks_only_fail_during_visible_interval(self):
        link = Link('a', 'o', 1, 3)
        self.assertIsNone(link.draw(Canvas(0)))
        self.assertIsNone(link.draw(Canvas(3.4)))
        with self.assertRaisesRegex(ValueError, 'anchor'):
            link.draw(Canvas(2))
        for t, x in [(.8, 60), (2, 110), (3.2, 60)]:
            c = Canvas(t)
            c.mark('a', Box(0, 0, 10, 30))
            c.mark('o', Box(110, 0, 10, 30))
            link.draw(c)
            self.assertAlmostEqual(c.ops[0].args[0][-1][0], x)


if __name__ == '__main__':
    unittest.main()
