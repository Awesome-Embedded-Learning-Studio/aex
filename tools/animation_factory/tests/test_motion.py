import unittest

from animation_factory import Box, Canvas
from animation_factory.motion import (
    Camera, Schedule, Timeline, delay, ease_in, ease_out, fade_in, fade_out, interpolate,
    keyframes, linear, parallel, repeat, reverse, sequence, slide, spring, stagger,
    state, tween, typewriter, wait, wipe,
)


class MotionTest(unittest.TestCase):
    def test_seek_and_timing(self):
        track = (Timeline({'start': .1}).cue('end', 'start', offset=.2)
                 .add(state('visible', True), 'start')
                 .keyframes('x', ('start', 3), ('end', 9), ease=linear)
                 .add(state('visible', False), 'end'))
        plan = track.compile()
        track.add(state('extra', 3))
        self.assertEqual(plan.time('end'), .3)
        for t, sample in ((1, {'visible': False, 'x': 9}), (0, {'x': 3}),
                          (.2, {'visible': True, 'x': 6}), (.3, {'visible': False, 'x': 9})):
            self.assertEqual(plan.at(t), sample)
        self.assertEqual(plan.value('x', 'start'), 3)
        self.assertIsNone(plan.value('visible', 0, None))
        with self.assertRaises(KeyError):
            plan.value('visible', 0)

    def test_animation_composition(self):
        clip = sequence(wait(.1), parallel(tween('x', 1, 5, 1, ease=ease_in),
                                           delay(.5, state('ready', True))))
        self.assertEqual(Schedule(clip).at(.6), {'x': 2, 'ready': True})
        self.assertEqual(Schedule(reverse(clip)).at(.5), {'x': 2, 'ready': True})
        loop = Schedule(repeat(clip, 100, alternate=True))
        self.assertEqual(len(loop.tracks['x']), 1)
        self.assertEqual(loop.value('x', 1.1), 5)
        self.assertEqual(loop.at(2.2), {'x': 1})
        self.assertEqual(loop.at(110), {'x': 1})
        self.assertEqual(Schedule(repeat(clip, 3)).at(3.3), {'x': 5, 'ready': True})
        states = Schedule(stagger(.2, state('a', 1), state('b', 2), state('c', 3)))
        self.assertEqual(states.at(.2), {'a': 1, 'b': 2})
        self.assertEqual(Schedule(keyframes('s', (.2,'go'), (.6,'end'), discrete=True)).at(.3),
                         {'s': 'go'})

    def test_invalid_compositions(self):
        with self.assertRaisesRegex(ValueError, 'conflicting writes'):
            Schedule(parallel(tween('x', 0, 1, 2), delay(1, state('x', 0))))
        for invalid in (lambda: keyframes('x', (1, 2), (1, 3)), lambda: wait(-1),
                        lambda: tween('color', 'red', 'green', .3), lambda: repeat(wait(1), 0),
                        lambda: tween('x', 1, 2, 0), lambda: Timeline().cue('x', -1),
                        lambda: Timeline().add(wait(3)).compile(2), lambda: spring(float('nan'))):
            with self.assertRaises(ValueError):
                invalid()

    def test_blending(self):
        self.assertEqual(interpolate('#000000', '#ffffff', .5), '#808080')
        self.assertEqual(interpolate((0, 2), (2, 4), .5), (1, 3))
        self.assertEqual(interpolate(Box(0,0,2,2), Box(2,2,4,4), .5), Box(1,1,3,3))
        self.assertEqual(ease_out(.5), .75)
        self.assertGreater(spring(.25), 1)
        self.assertEqual(typewriter('A文本', .7), 'A文')

    def test_camera_project_and_restore(self):
        viewport = Box(100, 100, 600, 400)
        target = Box(230, 305, 100, 50)
        camera = Camera(viewport)
        pose = camera.focus(target, max_zoom=3)
        self.assertEqual(pose.scale, 3)
        self.assertEqual(pose.project(target).center, viewport.center)
        self.assertEqual(pose.restore(), camera)
        self.assertEqual(interpolate(camera, pose, .5).scale, 2)
        self.assertEqual(camera.zoom(2, origin=target.center).project(target).center, target.center)
        self.assertEqual(camera.pan(3, -5).project(target), target.move(-3, 5))
        c = Canvas()
        with pose.apply(c, radius=8):
            c.mark('focus', target)
            self.assertEqual(c.state.clips[0], (viewport, 8))
        self.assertEqual(c.targets['focus'], pose.project(target))
        with self.assertRaises(ValueError):
            pose.focus(target, padding=300)

    def test_group_scopes(self):
        c = Canvas()
        initial = c.state
        with fade_in(c, .5), fade_out(c, .2), slide(c, .5, dx=50, dy=0):
            self.assertAlmostEqual(c.state.opacity, .4)
            with wipe(c, Box(1, 2, 100, 40), .3, 'left'):
                self.assertEqual(c.state.clips[0][0], Box(96, 2, 30, 40))
        self.assertEqual(c.state, initial)
