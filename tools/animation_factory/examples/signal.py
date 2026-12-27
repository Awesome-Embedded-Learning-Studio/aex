"""Three cuts using two independent clocks, custom composition and stock components."""

from animation_factory import Box
from animation_factory.annotations import TextRun, rich_text
from animation_factory.editing import Edit, Shot
from animation_factory.motion import Timeline, parallel, stagger, tween
from animation_factory.presentation import Series, caption, chapter, comparison, plot
from animation_factory.widgets import ProgressDialog

edit = Edit([Shot('title', 'intro', 0, 2.5),
             Shot('signal', 'demo', 10, 16, {'start': 10.35, 'explain': 13.4}),
             Shot('save', 'demo', 16, 20)])
curve = (8, 22, 13, 51, 42, 55, 29, 58, 34, 76, 67, 88, 50, 70)
mean = tuple(sum(curve[max(0, i-2):i+1])/min(3, i+1) for i in range(len(curve)))
plan = (Timeline().add(parallel(tween('level', 0, 1, 3.4),
                               stagger(.15, tween('fade', 0, 1, .4), tween('note', 0, 1, .7))))
        .compile())


def title(c):
    chapter(c, Box(160, 225, 1600, 600), 'Moving average', kicker='SIGNALS   /   01',
            subtitle='What changes when each point remembers its neighbors?', progress=c.progress(0, .75))


def signal(c):
    p = c.theme
    rich_text(c, [TextRun('Window size   ', p.muted), TextRun('3', p.gold, 'bold')], 128, 171, 58)
    a, b = comparison(c, Box(128, 287, 1664, 480), 'Samples', 'Trailing mean')
    u = c.progress('start', 4.5)
    plot(c, a.inset(24), [Series(curve, p.blue)], progress=u, limits=(0, 100))
    plot(c, b.inset(24), [Series(mean, p.green)], progress=u, limits=(0, 100))
    caption(c, Box(128, 845, 1664, 105), 'Each point averages up to three recent samples.',
            progress=c.progress('explain', .5))


def save(c):
    s = plan.at(c.t)
    with c.group(opacity=s['fade']):
        ProgressDialog().draw(c, Box(440, 330, 1040, 355), 'Export', 'averages.csv', s['level'], size=42)
    with c.group(opacity=s['note']):
        c.text('14 samples', 960, 808, 38, c.theme.muted, align='center')


scene = edit.compose('signal', {'title': title, 'signal': signal, 'save': save})
