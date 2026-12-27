"""Check UI geometry, interchangeable painters and frame-local animation."""

from dataclasses import replace
import unittest
from unittest.mock import Mock

from animation_factory.canvas import Canvas, Scene
from animation_factory.model import Box, metrics
from animation_factory.widgets import (
    ActionRow, ProgressDialog, button, card, input_field, list_view, notification,
    pointer, progress_bar, spinner, window,
)


class WidgetTest(unittest.TestCase):
    def test_window_local_geometry_world_marks_and_theme_scope(self):
        c = Canvas()
        original = c.theme
        theme = replace(original, panel='#301e18', green='#fab357', radius=11)
        box = Box(40, 60, 540, 250)
        with c.group(theme=theme, x=12, y=22, scale=2):
            body = window(c, box, 'Panel', bar_height=80, close_hover=1, name='pane')
            self.assertEqual(body, Box(40, 140, 540, 170))
            self.assertEqual(c.targets['pane.body'], c.state.bounds(body))
            self.assertTrue(c.targets['pane'].contains(c.targets['pane.close']))
            self.assertEqual(c.ops[0].fill, theme.panel)
            self.assertEqual(c.ops[0].args, (box, theme.radius))
            self.assertEqual(c.ops[1].fill, theme.green)
            self.assertEqual(next(o.fill for o in c.ops if o.tag == 'window.hover'), theme.red)
        self.assertIs(c.theme, original)
        card(c, box, width=0, radius=0)
        self.assertIsNone(c.ops[-1].stroke)
        self.assertEqual(c.ops[-1].args, (box, 0))
        with self.assertRaises(ValueError):
            window(c, box, 'Panel', bar_height=box.h)

    def test_action_row_substitutes_painters_and_inherits_spacing(self):
        field, action = Mock(), Mock()
        c = Canvas()
        row = ActionRow(field=field, action=action)
        with c.group(theme=replace(c.theme, gap=16), y=11):
            left, right = row.draw(c, Box(0, 0, 800, 90), 'data', 'Run', focus=1,
                                   press=.5, action_width=140, name='form')
        self.assertEqual(left.w, 644)
        self.assertEqual(right.x, left.right + 16)
        self.assertEqual(c.targets['form.action'], right.move(0, 11))
        self.assertEqual(c.targets['form.field'], left.move(0, 11))
        self.assertEqual(field.call_args.args, (c, left, 'data'))
        self.assertEqual(field.call_args.kwargs['focus'], 1)
        self.assertEqual(action.call_args.args, (c, right, 'Run'))
        self.assertEqual(action.call_args.kwargs['press'], .5)
        self.assertFalse(c.ops)
        with self.assertRaises(ValueError):
            row.draw(c, Box(0, 0, 100, 70), '', 'OK', action_width=90)

    def test_pressed_button_scales_around_its_center(self):
        c = Canvas()
        b = Box(80, 30, 180, 80)
        self.assertEqual(button(c, b, 'OK', press=1), b)
        state = c.ops[0].state
        self.assertLess(state.scale, 1)
        self.assertEqual(state.point(*b.center), b.center)
        self.assertEqual(c.state.scale, 1)

    def test_input_keeps_the_caret_within_the_field(self):
        box = Box(100, 140, 360, 76)
        for value in ('', 'data', 'overflow'*4):
            with self.subTest(value=value):
                c = Canvas()
                text = input_field(c, box, value, focus=1, caret=1, placeholder='Enter text')
                caret = next(o.args[0] for o in c.ops if o.tag == 'caret')
                self.assertTrue(box.contains(caret))
                self.assertTrue(box.contains(text))
                self.assertEqual(caret.intersection(text).w, 0)
                self.assertEqual([o.args[0] for o in c.ops if o.kind == 'text'], [value or 'Enter text'])
        c = Canvas()
        input_field(c, box, 'data', focus=0, caret=1)
        self.assertFalse(any(o.tag == 'caret' for o in c.ops))

    def test_bar_clamps_both_ends_and_uses_local_accent(self):
        b = Box(0, 0, 300, 12)
        for value, width in [(-1, 0), (0, 0), (.25, 75), (1.2, 300)]:
            c = Canvas()
            self.assertEqual(progress_bar(c, b, value, accent=c.theme.gold).w, width)
            self.assertEqual(len(c.ops), 2 if width else 1)
            if width:
                self.assertEqual(c.ops[-1].fill, c.theme.gold)
        for invalid in (float('inf'), float('nan')):
            with self.assertRaises(ValueError):
                progress_bar(c, b, invalid)

    def test_dialog_delegates_and_shows_exact_percentages(self):
        box = Box(20, 30, 660, 280)
        body = Box(36, 108, 600, 186)
        for fraction, expected in [(.29, '29%'), (.58, '58%'), (.999, '99%'), (2, '100%')]:
            c = Canvas()
            frame, meter = Mock(return_value=body), Mock()
            track = ProgressDialog(frame, meter).draw(c, box, 'Task', 'Working', fraction,
                                                      accent=c.theme.blue, name='task')
            self.assertEqual(frame.call_args.args, (c, box, 'Task'))
            self.assertEqual(c.targets['task.track'], track)
            self.assertTrue(body.contains(track))
            meter.assert_called_once_with(c, track, min(1, fraction), accent=c.theme.blue)
            self.assertEqual([op.args[0] for op in c.ops], [expected, 'Working'])

    def test_list_draws_only_intersecting_rows_and_clamps_scroll(self):
        box = Box(100, 200, 300, 100)
        items = ['one', 'two', 'three', 'four']
        for offset, expected in [(-3, [0, 1]), (.5, [0, 1, 2]), (8, [2, 3])]:
            c = Canvas()
            rows = []

            def draw(canvas, row, i, text):
                self.assertEqual(canvas.state.clips, ((box, 0),))
                self.assertEqual(text, items[i])
                self.assertGreater(row.intersection(box).h, 0)
                rows.append(i)

            list_view(c, box, items, row_height=50, scroll=offset, draw_row=draw)
            self.assertEqual(rows, expected)
            self.assertFalse(c.state.clips)
            thumb = next(o.args[0] for o in c.ops if o.tag == 'scroll.thumb')
            self.assertTrue(box.contains(thumb))
            self.assertEqual(thumb.h, 50)
            if offset > 2:
                self.assertEqual(thumb.bottom, box.bottom)

    def test_default_rows_allow_negative_glyph_bearings_and_tag_partial_rows(self):
        c = Canvas()
        box = Box(120, 60, 380, 140)
        list_view(c, box, ['first', 'january', 'last'], scroll=.5)
        labels = [o for o in c.ops if o.kind == 'text']
        self.assertEqual([o.tag for o in labels], ['crop', '', 'crop'])
        text, x, _, size, face = labels[1].args
        self.assertGreaterEqual(x + metrics(face, size, text)[1][0], box.x)
        empty = Canvas()
        list_view(empty, box, [])
        self.assertFalse(empty.ops)
        with self.assertRaises(ValueError):
            list_view(empty, box, ['bad'], row_height=0)

    def test_cursor_and_spinner_have_no_playback_state(self):
        def draw(c):
            spinner(c, (100, 120))
            pointer(c, (310, 220), click=c.progress(0, 1), size=80)

        scene = Scene('interaction', 2., draw)
        middle = scene.frame(.5)
        self.assertNotEqual(middle.ops, scene.frame(.9).ops)
        self.assertFalse(any(o.tag == 'click' for o in scene.frame(0).ops))
        self.assertEqual(middle.ops, scene.frame(.5).ops)
        tip = next(o for o in middle.ops if o.tag == 'pointer')
        self.assertEqual(tip.state.point(*tip.args[0][0]), (310, 220))
        self.assertEqual(next(o for o in middle.ops if o.tag == 'click').state.opacity, .5)
        self.assertEqual(len([o for o in middle.ops if o.tag == 'spinner']), 12)

    def test_notification_has_optional_detail_and_inherits_accent(self):
        b = Box(20, 40, 360, 120)
        for detail in ('', 'Additional detail'):
            c = Canvas()
            with c.group(theme=replace(c.theme, gold='#df986e')):
                notification(c, b, 'Notice', detail)
            labels = [o for o in c.ops if o.kind == 'text']
            self.assertEqual(labels[0].fill, '#df986e')
            self.assertEqual(len(labels), 2 if detail else 1)
            if detail:
                self.assertLess(labels[0].args[2], labels[1].args[2])
