"""Bring two code revisions into one aligned view."""

from animation_factory import Box, Scene
from animation_factory.code import CodeDiff
from animation_factory.motion import fade_in, slide
from animation_factory.presentation import caption

change = CodeDiff('def first(items):\n    return items[0]',
                  'def first(items):\n    if not items:\n        return None\n    return items[0]',
                  language='python', size=39, line_height=76)


def draw(c):
    c.text('An empty list', 118, 175, 72, font='head')
    c.text('BEFORE', 120, 320, 34, c.theme.red, font='bold')
    c.text('AFTER', 975, 320, 34, c.theme.green, font='bold')
    u = c.progress(.2, .6)
    with fade_in(c, u), slide(c, u):
        change.draw(c, Box(120, 400, 1680, 400))
    caption(c, Box(120, 820, 1680, 114), 'Check for an empty input before indexing the list.',
            progress=c.progress(1.5, .7))


scene = Scene('diff', 5, draw)
