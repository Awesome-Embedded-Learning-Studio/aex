"""A small silent scene with a replaceable code annotation and a named cue."""

from animation_factory import Box, Scene
from animation_factory.annotations import arrow, ring
from animation_factory.code import CodeBlock, ExplainCode
from animation_factory.motion import slide

code = CodeBlock('auto value = queue.front();\nqueue.pop();\nreturn value;', size=56)
focus = code.find(1, 'front')
recipe = ExplainCode(code, focus, annotation=ring)


def draw(c):
    p = c.theme
    c.text('Reading a queue', 145, 170, 72, p.green, font='head')
    area = Box(145, 305, 1630, 410)
    c.rect(area, p.panel, 26)
    mark = recipe.draw(c, area.inset(65), progress=c.progress('read', .8), mark='focus')
    u = c.progress('note', .75)
    with c.group(opacity=u), slide(c, u):
        c.text('Read the first element before removing it.', 145, 868, 52, p.gold)
        arrow(c, (1350, 854), mark.anchor(1.2, 1.), u, bend=215)


scene = Scene('selection', 5, draw, cues={'read': .6, 'note': 1.7})
