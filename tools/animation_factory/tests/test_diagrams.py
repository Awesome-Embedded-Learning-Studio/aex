"""Layout and diagram checks against local geometry and backend-neutral drawing commands."""

import unittest

from animation_factory.canvas import Canvas
from animation_factory.diagrams import (
    FlowEdge, FlowNode, MemoryBlock, flowchart, lifetime, memory_blocks, memory_stack,
    pointer, swimlanes, timeline,
)
from animation_factory.layout import align, column, fr, grid, paragraph, row, stack, wrap_text
from animation_factory.model import Box


class LayoutTests(unittest.TestCase):
    def test_fractional_tracks_take_only_free_space(self):
        box = Box(25, 50, 510, 210)
        widths = row(box, [40, fr(2), fr()], gap=10)
        self.assertEqual([b.w for b in widths], [40, 300, 150])
        self.assertEqual(widths[-1].right, box.right)
        self.assertEqual(column(box, 2, gap=10)[1], Box(25, 160, 510, 100))
        self.assertEqual(row(box, [50, 50], justify='between')[1].right, box.right)
        self.assertEqual(column(box, [50], justify='end')[0].bottom, box.bottom)
        self.assertEqual(row(box, [130], justify='center')[0].cx, box.cx)

    def test_nested_grid_and_offset_stack(self):
        box = Box(20, 50, 300, 200)
        cells = grid(box, [100, fr()], 2, gap=(8, 10))
        self.assertEqual(cells[1], Box(128, 50, 192, 95))
        self.assertEqual(cells[2], Box(20, 155, 100, 95))
        top = align(cells[1], 55, 35, x=1, y=0)
        self.assertEqual(top.anchor(1, 0), cells[1].anchor(1, 0))
        a, b = stack(cells[2], [(50, 25), (10, 15)], dx=8, dy=-4)
        self.assertEqual(a.center, cells[2].center)
        self.assertEqual(b.center, a.move(8, -4).center)

    def test_invalid_layout_rejected(self):
        b = Box(0, 0, 90, 60)
        for tracks in (0, -1, [], [91], [-5, fr()], [float('inf')]):
            with self.subTest(tracks=tracks), self.assertRaises(ValueError):
                row(b, tracks)
        for weight in (0, -1, float('nan')):
            with self.subTest(weight=weight), self.assertRaises(ValueError):
                fr(weight)
        with self.assertRaisesRegex(ValueError, 'exceed'):
            grid(b, 2, 2, gap=(0, 61))
        with self.assertRaises(ValueError):
            column(b, 2, gap=-1)
        with self.assertRaises(ValueError):
            row(b, 2, justify='unknown')

    def test_wrap_words_and_hard_breaks_before_zoom(self):
        c = Canvas()
        width = c.measure('abcd', 34, 'mono')
        text = 'ab cd\n\nabcdef\r\nxy'
        with c.group(scale=2.1):
            self.assertEqual(wrap_text(c, text, width, 34, 'mono'), ('ab', 'cd', '', 'abcd', 'ef', 'xy'))
        width = max(c.measure(s, 34) for s in ('甲乙', '乙。'))
        self.assertEqual(wrap_text(c, '甲乙。', width, 34), ('甲', '乙。'))
        width = c.measure('alpha beta', 34)
        self.assertEqual(wrap_text(c, 'alpha beta,', width, 34), ('alpha', 'beta,'))
        self.assertEqual(wrap_text(c, 'alpha beta，', width, 34), ('alpha', 'beta，'))
        with self.assertRaisesRegex(ValueError, 'character'):
            wrap_text(c, 'W', .1)

    def test_paragraph_returns_full_local_geometry(self):
        c = Canvas()
        area = Box(15, 24, 300, 200)
        with self.assertRaisesRegex(ValueError, 'paragraph needs'):
            paragraph(c, area, 'a\nb', line_height=190)
        self.assertEqual(c.ops, [])
        with c.group(x=100, scale=3):
            lines = paragraph(c, area, 'a\n\nb', 30, align='center', valign='bottom', line_height=50)
        self.assertEqual(len(c.ops), 2)
        self.assertEqual([line.cx for line in lines], [area.cx] * 3)
        self.assertEqual(lines[1].w, 0)
        self.assertEqual(lines[0].y, area.bottom - 130)
        self.assertEqual(lines[-1].bottom, area.bottom)


class DiagramTests(unittest.TestCase):
    def test_memory_anchors_survive_partial_reveal_and_transform(self):
        c = Canvas()
        area = Box(5, 10, 310, 210)
        with c.group(x=80, scale=2):
            cells = memory_blocks(c, area, ['A', MemoryBlock('B', c.theme.gold, 2)],
                                  progress=.25, gap=10, name='page')
        self.assertEqual([cell.w for cell in cells], [100, 200])
        self.assertEqual(c.targets['page.1'], Box(310, 20, 400, 420))
        self.assertEqual([op.state.opacity for op in c.ops], [.5, .5])
        self.assertEqual(c.ops[-1].args[0], 'A')
        frames = memory_stack(c, area, ['f', 'g'], gap=10, name='stack')
        self.assertEqual(frames[1], Box(5, 120, 310, 100))
        self.assertEqual(c.targets['stack.1'], frames[1])

    def test_pointer_reports_moving_tip_from_facing_sides(self):
        c = Canvas()
        a, b = Box(0, 0, 100, 80), Box(300, 0, 100, 80)
        self.assertEqual(pointer(c, a, b, 0), (100, 40))
        self.assertEqual(c.ops, [])
        self.assertEqual(pointer(c, b, a, .75), (150, 40))
        self.assertEqual(pointer(c, (50, 240), a, bend=80), (50, 80))
        self.assertEqual(pointer(c, a, (50, 240), .5), (50, 160))

    def test_flowchart_keeps_node_marks_independent_of_edges(self):
        c = Canvas()
        a, b, d = row(Box(50, 120, 1000, 140), 3, gap=110)
        nodes = {'a': FlowNode(a, 'A', shape='state'),
                 'b': FlowNode(b, 'B', shape='decision', detail='?'),
                 'd': FlowNode(d, 'D', progress=0)}
        links = [FlowEdge('a', 'a'), FlowEdge('a', 'a', bend=70), FlowEdge('a', 'b', label='go'),
                 FlowEdge('b', 'd', progress=.5, start=(1, .5), end=(0, .5))]
        self.assertEqual(flowchart(c, nodes, links, name='graph')['a'], a)
        self.assertEqual(c.targets['graph.d'], d)
        self.assertEqual([op.args[0] for op in c.ops if op.kind == 'text'], ['go', 'A', 'B', '?'])
        loop, bottom, link, part = [op.args[0] for op in c.ops if op.tag == 'arrow']
        self.assertLess(min(y for _, y in loop), a.y)
        self.assertEqual(bottom[0][1], a.bottom)
        self.assertGreater(max(y for _, y in bottom), a.bottom)
        self.assertEqual((link[0], link[-1]), (a.anchor(1), b.anchor(0)))
        self.assertEqual(part[-1], ((b.right + d.x)/2, b.cy))

    def test_timeline_order_and_endpoint_boxes(self):
        area = Box(30, 40, 850, 96)
        c = Canvas()
        dots = timeline(c, area, [(0., 'start'), (.5, 'step'), (1., 'end')],
                        progress=.6, name='clock')
        self.assertAlmostEqual(dots[0].x, area.x)
        self.assertAlmostEqual(dots[-1].right, area.right)
        self.assertAlmostEqual(c.targets['clock.1'].cx, area.cx)
        self.assertEqual([op.fill for op in c.ops if op.tag == 'milestone'],
                         [c.theme.green, c.theme.green, c.theme.muted])
        for times in ((0, .5, .3), (-1, .2), (0, 0), (1.1,)):
            with self.subTest(times=times), self.assertRaisesRegex(ValueError, 'milestones'):
                timeline(c, area, [(t, '') for t in times])

    def test_lifetime_and_messages_share_lane_time(self):
        c = Canvas()
        a, b = swimlanes(c, Box(0, 0, 880, 220), ['A', 'B'], gap=20, label_width=80, name='lane')
        self.assertEqual(c.targets['lane.0'], Box(80, 0, 800, 100))
        self.assertEqual(a.x, b.x)
        span = lifetime(c, a, .25, .75, progress=.5, name='task')
        self.assertEqual(c.targets['task'], Box(280, 0, 400, 100))
        bar, = [op.args[0] for op in c.ops if op.tag == 'lifetime']
        self.assertEqual(bar.right, a.cx)
        self.assertEqual(pointer(c, span.anchor(1, 1), b.anchor(.75, 0)), (span.right, b.y))
        prior = len(c.ops)
        lifetime(c, b, .6, .9, progress=.59)
        self.assertEqual(len(c.ops), prior)

    def test_invalid_diagrams_fail_at_the_component(self):
        c = Canvas()
        area = Box(0, 0, 200, 200)
        with self.assertRaisesRegex(ValueError, 'missing'):
            flowchart(c, {'a': FlowNode(area, 'A')}, [FlowEdge('a', 'missing')])
        with self.assertRaisesRegex(ValueError, 'shape'):
            flowchart(c, {'a': FlowNode(area, 'A', shape='unknown')})
        with self.assertRaisesRegex(ValueError, 'lifetime'):
            lifetime(c, area, .8, .5)
        with self.assertRaisesRegex(ValueError, 'weight'):
            memory_blocks(c, area, [MemoryBlock(weight=-1)])


if __name__ == '__main__':
    unittest.main()
