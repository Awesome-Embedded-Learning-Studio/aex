"""Silent diagram: a single envelope travels between moving endpoints."""

from animation_factory import Box, Scene, mix
from animation_factory.effects import morph_box, packet, ripple, route, trace


CUES = {'send': 1.0, 'arrive': 4.2}
FLIGHT = CUES['arrive'] - CUES['send']


def heading(c, stage):
    p = c.theme
    c.text('消息传递', 124, 111, 60, font='head')
    c.line([(124, 188), (1796, 188)], p.rule, 2)
    for i, label in enumerate(('待发送', '传输中', '已送达')):
        x = 1190 + 226*i
        ink = (p.blue, p.gold, p.green)[i] if i == stage else p.muted
        c.circle(x, 114, 9, ink if i == stage else None, stroke=ink, width=3)
        c.text(label, x+28, 114, 36, ink, font='head' if i == stage else 'body')
        if i < 2:
            c.line([(x+160, 114), (x+193, 114)], p.rule, 3)


def station(c, box, sender, received):
    p = c.theme
    accent = p.blue if sender else mix(p.muted, p.green, received)
    x, y = box.center
    with c.group(x=x, y=y):
        c.circle(0, 0, 126, mix(p.bg, accent, .07))
        c.circle(0, 0, 110, mix(p.panel, accent, .09), stroke=accent, width=4)
        if sender:
            c.polygon([(-61, -12), (55, -54), (19, 62), (-9, 21)], accent)
            c.line([(-9, 21), (28, -21)], p.panel, 6)
        else:
            with c.group(opacity=1-received):
                c.line([(-54, 6), (-35, -37), (35, -37), (54, 6), (54, 40),
                        (-54, 40), (-54, 6), (-19, 6), (-11, 19), (11, 19),
                        (19, 6), (54, 6)], accent, 8)
            first = c.progress('arrive', .23)
            last = c.progress(CUES['arrive'] + .23, .36)
            if first:
                c.line([(-48, 0), (-48+34*first, 34*first)], p.green, 14)
            if last:
                c.line([(-14, 34), (-14+66*last, 34-72*last)], p.green, 14)
        c.text('发送者' if sender else '接收者', 0, 187, 50, font='head', align='center')


def draw(c):
    p = c.theme
    sent = c.at('send') >= 0
    arrived = c.at('arrive') >= 0
    heading(c, 2 if arrived else int(sent))
    sender = morph_box(Box(102, 498, 220, 220), Box(210, 440, 220, 220),
                       c.progress(0, 1), bend=-18)
    receiver = morph_box(Box(1544, 506, 220, 220), Box(1490, 440, 220, 220),
                         c.progress('send', 2.5), bend=24)
    path = route(c, sender, receiver, bend=-232)
    u = c.progress('send', FLIGHT, ease=lambda f: f*(.7+.3*f*(3-2*f)))
    received = c.progress('arrive', .27)
    for i in range(42):
        c.line([path.at(i/42), path.at((i+.45)/42)], p.rule, 5)
    trace(c, path, u, color=mix(p.blue, p.green, received), width=6, head=False)
    station(c, sender, True, 0)
    station(c, receiver, False, received)
    ripple(c, path.at(0), c.progress('send', .68), color=p.blue, radius=85, width=6)
    point = packet(c, path, u, color=p.gold, tail=.115, radius=15)
    if 0 < u < 1:
        size = min(1, 13*u, 13*(1-u))
        with c.group(x=point[0], y=point[1], scale=size, angle=24*(2*u-1)):
            c.rect(Box(-60, -43, 120, 86), p.gold, 12, stroke=p.bg, width=5)
            c.line([(-55, -30), (0, 9), (55, -30)], p.bg, 6)
    ripple(c, path.at(1), c.progress('arrive', .76), color=p.green, radius=102, width=7)
    ripple(c, receiver.center, c.progress('arrive', 1.16), color=p.green, radius=178, width=6)


scene = Scene('message', 6, draw, cues=CUES)
