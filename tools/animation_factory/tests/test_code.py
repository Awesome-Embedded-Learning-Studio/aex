"""Source anchors and recipe composition, without rasterization or project assets."""

from dataclasses import replace
import unittest

from animation_factory.camera import Camera
from animation_factory.canvas import Canvas, Scene
from animation_factory.code import CodeBlock, CodeDiff, ExplainCode, ExplainDiagnostic, Span, Terminal
from animation_factory.model import Box


class CodeTest(unittest.TestCase):
    def setUp(self):
        self.c = Canvas()
        self.area = Box(80, 100, 1160, 600)

    def text(self):
        return [op for op in self.c.ops if op.kind == 'text']

    def test_original_coordinates_survive_cropping_tabs_and_repeated_text(self):
        block = CodeBlock('skip\r\n   value\r\n  \tvalue + value; // note',
                          rows=(Span(3, 2, 17), None, 2), size=36, line_height=60, numbers=False)
        s = block.find(3, 'value', occurrence=2)
        self.assertEqual(s, Span(3, 11, 16))
        focus = block.span(self.c, self.area, s)
        self.assertEqual(self.c.ops, [])
        self.assertEqual(focus.cy, self.area.y + 30)
        self.assertEqual(block.span(self.c, self.area, 2).cy, focus.cy + 120)
        self.assertAlmostEqual(focus.x, self.area.x + self.c.measure('  value + ', 36, 'mono'))
        self.assertAlmostEqual(focus.w, self.c.measure('value', 36, 'mono'))
        self.assertEqual(block.span(self.c, self.area, Span(3, 11, 11)).x, focus.x)
        self.assertEqual(block.draw(self.c, self.area, target=s, dim=.4), focus)
        selected, = [op for op in self.text() if op.state.opacity == 1]
        self.assertEqual(selected.args[:2], ('value', focus.x))

    def test_mixed_scripts_and_syntax_use_matching_faces(self):
        block = CodeBlock('int run() { return 7; } // 数据', numbers=False)
        focus = block.draw(self.c, self.area, target=block.find(1, '数据'))
        tokens = {op.args[0]: op for op in self.text()}
        self.assertEqual(tokens['数据'].args[4], self.c.fonts.body)
        self.assertEqual(tokens['数据'].args[1], focus.x)
        self.assertEqual(tokens['数据'].fill, self.c.theme.muted)
        self.assertEqual(tokens['int'].fill, self.c.theme.violet)
        self.assertEqual(tokens['run'].fill, self.c.theme.blue)
        self.assertEqual(tokens['7'].fill, self.c.theme.gold)
        py = CodeBlock('print("# literal")  # comment', language='python')
        py.draw(self.c, self.area)
        tokens = {op.args[0]: op.fill for op in self.text()}
        self.assertEqual(tokens['"# literal"'], self.c.theme.green)
        self.assertEqual(tokens['# comment'], self.c.theme.muted)

    def test_reject_missing_and_ambiguous_source_locations(self):
        block = CodeBlock('top\nthree', rows=[Span(2, 1, 4)])
        for target in (1, 3, Span(2, 0, 2), Span(2, 3, 5), Span(2, 2)):
            with self.subTest(target=target), self.assertRaises(ValueError):
                block.span(self.c, self.area, target)
        for rows in ((2, 2), (3,), (Span(1, 0, 6),)):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                replace(block, rows=rows).draw(self.c, self.area)
        with self.assertRaisesRegex(ValueError, 'occurrence 2'):
            block.find(2, 'th', occurrence=2)
        with self.assertRaises(ValueError):
            Span(0)
        with self.assertRaises(ValueError):
            Span(1, 3, 1)
        with self.assertRaises(ValueError):
            replace(block, size=0)

    def test_prompt_is_not_a_source_row_and_context_crop_is_explicit(self):
        terminal = Terminal('one\ncode=E2!\nsummary E2', command='test', line_height=72)
        s = terminal.find(2, 'E2')
        b = terminal.draw(self.c, self.area, command_progress=.5, cursor=True, target=s,
                          colors={2: self.c.theme.red}, opacity={1: 0}, tag='crop')
        self.assertEqual(b.cy, self.area.y + 2.5*72)
        self.assertEqual(terminal.span(self.c, self.area, terminal.find(3, 'E2')).cy, b.cy + 72)
        self.assertEqual([op.args[0] for op in self.text()], ['te', 'code=', 'E2', '!', 'summary E2'])
        hot, = [op for op in self.text() if op.tag != 'crop']
        self.assertEqual(hot.args[:2], ('E2', b.x))
        self.assertEqual(hot.fill, self.c.theme.red)
        self.assertTrue(any(op.kind == 'rect' and op.fill == self.c.theme.green for op in self.c.ops))

    def test_recipe_substitution_and_projected_world_mark(self):
        events = []

        def mark(canvas, target, progress, color):
            events.append((len(canvas.ops), target, progress, color))

        block = CodeBlock('data = get()')
        recipe = ExplainCode(block, block.find(1, 'get'), selection=mark, annotation=mark,
                             camera=lambda c, box, focus: Camera(box).focus(focus, max_zoom=2))
        local = block.span(self.c, self.area, recipe.target)
        with self.c.group(x=14, y=29, scale=.8):
            projected = recipe.draw(self.c, self.area, progress=.35, color='#abcdef', mark='picked')
            world = self.c.state.bounds(projected)
        self.assertEqual(events[0], (0, local, .35, '#abcdef'))
        self.assertEqual(events[1], (len(self.c.ops), local, .35, '#abcdef'))
        self.assertEqual(projected.center, self.area.center)
        self.assertAlmostEqual(projected.w, local.w * 2)
        self.assertAlmostEqual(self.c.targets['picked'].x, world.x)
        self.assertAlmostEqual(self.c.targets['picked'].w, world.w)

    def test_diagnostic_random_access_and_default_camera(self):
        term = Terminal('x: code=13\nsummary code=13')
        recipe = ExplainDiagnostic(term, term.find(1, 'code=13'))

        def draw(canvas):
            recipe.draw(canvas, self.area, zoom=canvas.progress(0, 1), mark='focus')

        scene = Scene('report', 1, draw)
        final = scene.frame(1)
        start = scene.frame(0)
        self.assertEqual(scene.frame(1).ops, final.ops)
        self.assertEqual(final.targets['focus'].center, self.area.center)
        self.assertAlmostEqual(final.targets['focus'].w, start.targets['focus'].w * 3)
        self.assertTrue(any(op.tag == 'underline' for op in final.ops))
        self.assertEqual(final.ops[0].fill, final.theme.red)

    def test_diff_aligns_following_rows_after_insertions_and_deletions(self):
        CodeDiff('a\nb\nc\nd', 'a\nx\ny\nb\nd', line_height=52).draw(self.c, self.area)
        for name in ('a', 'b', 'd'):
            left, right = [op for op in self.text() if op.args[0] == name]
            self.assertEqual(left.args[2], right.args[2])
            self.assertLess(left.args[1], right.args[1])
        signs = [(op.args[0], op.fill) for op in self.text() if op.args[0] in ('+', '-')]
        self.assertEqual(signs, [('-', self.c.theme.red)] + [('+', self.c.theme.green)]*2)


if __name__ == '__main__':
    unittest.main()
