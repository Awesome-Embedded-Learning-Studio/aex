"""A silent single-sequence example. Change CUES, not per-frame counters."""

from animation_factory import Box, Scene, mix
from animation_factory.code import CodeBlock
from animation_factory.effects import morph_box, move_focus, packet, ripple, route, trace, rolling_number
from animation_factory.relations import Link, Relations
from animation_factory.widgets import ProgressDialog, pointer


CUES = dict(split=1., progress=4., finish=4.7, error=5.4, check=6.1, update=7.9,
            click=9.9, clear=10.85, late=12.3, reject=13.6, exit=15.7)
if any(a >= b for a, b in zip(list(CUES.values()), list(CUES.values())[1:])):
    raise ValueError('relay cues must follow the order in CUES')
if CUES['progress']-CUES['split'] < 2.75 or CUES['late']-CUES['clear'] < .63:
    raise ValueError('allow the window to finish moving or closing before a new request')
CALLBACKS = (('progress', '进度回调'), ('finish', '完成回调'), ('error', '出错回调'))
OBSERVERS = Relations(Link(key, 'state', CUES[key], CUES['exit'] + .78*i)
                      for i, (key, _) in enumerate(CALLBACKS))
VIEW = ProgressDialog()
GUARD = CodeBlock('if (weak)    weak->set_progress(p);', numbers=False, size=42)


def draw(c):
    p = c.theme
    c.text('窗口关了，回调去哪里查询？', 120, 111, 58, font='head')
    c.text('同一序列  /  设计示意', 1800, 110, 32, p.muted, align='right')
    c.line([(120, 190), (1800, 190)], p.rule, 2)

    # Use the same object through the layout change. The progress can only advance.
    view = morph_box(Box(615, 326, 690, 310), Box(118, 353, 525, 262),
                     c.progress('split', 1.65), bend=38)
    state = Box(804, 388, 320, 192)
    c.mark('window', view)
    c.mark('state', state)
    invalid = c.at('clear') >= 0
    closing = c.progress('clear', .63)
    accent = p.red if invalid else p.green
    if closing < 1:
        with c.group(opacity=1-closing, scale=1-.09*closing, origin=view.center):
            VIEW.draw(c, view, '下载进度', '照片.jpg', .93 + .04*c.progress('update', .86),
                      close_hover=c.progress(CUES['click']-.6, .45), name='dialog', size=36)
        if c.at('click') > -1:
            q = c.progress(CUES['click']-.95, .87)
            target = view.anchor(1, 0)
            pointer(c, (target[0]-47+100*(1-q), target[1]+39-90*(1-q)), click=c.progress('click'))
    else:
        c.rect(view, radius=p.radius, stroke=p.rule, width=3)
        c.text('窗口已销毁', *view.center, 41, p.muted, align='center')

    with c.group(opacity=c.progress(CUES['split']+1.42, .72)):
        c.rect(state, p.panel, p.radius, stroke=accent, width=3)
        c.text('State', state.cx, state.cy-33, 48, font='bold', align='center')
        c.text('无效' if invalid else '有效', state.cx, state.cy+37, 40, accent, align='center')
    bridge = route(c, 'window', 'state')
    trace(c, bridge, c.progress(CUES['split']+1.7, .54), release=closing, color=p.green)
    packet(c, bridge, c.progress('click', CUES['clear']-CUES['click']), color=p.red)
    ripple(c, bridge.at(1), c.progress('clear'), color=p.red)

    for i, link in enumerate(OBSERVERS.links):
        card = Box(1380, 259+i*165, 418, 120)
        c.mark(link.source, card)
        active = link.active(c.t)
        selected = ((i == 0 and CUES['check'] <= c.t < CUES['update']+1.02) or
                    (i == 1 and CUES['late'] <= c.t < CUES['reject']+1.5))
        with c.group(opacity=c.progress(link.start-1.1, .5)):
            c.rect(card, mix(p.panel, p.blue, .16 if selected else 0), p.radius,
                   stroke=p.blue if selected else p.rule, width=3)
            c.text(CALLBACKS[i][1], *card.center, 40, p.ink if active else p.muted,
                   font='head', align='center')
        path = link.draw(c, start=(0, .5), end=(1, .22+i*.28), bend=(i-1)*34,
                         color=p.blue, grow=.55, retract=.48)
        if path and i != 2:
            request = CUES['late' if i else 'check']
            response = CUES['reject'] if i else (request+CUES['update'])/2
            arrival = min(response+.85, CUES['exit']) if i else CUES['update']
            packet(c, path, c.progress(request, response-request), color=p.blue)
            ripple(c, path.at(1), c.progress(response, .49), color=accent)
            packet(c, path, c.progress(response, arrival-response), color=accent, reverse=True)
            ripple(c, path.at(0), c.progress(arrival, .85), color=accent)

    if c.at('progress') >= -.9:
        with c.group(opacity=c.progress(CUES['progress']-.9, .62)):
            c.text('观察者', 896, 686, 35, p.muted, align='center')
            rolling_number(c, Box(978, 641, 90, 90), *OBSERVERS.roll('state', c.t), color=p.blue)

    # This is an interface illustration, not console output. A late call stops at the guard.
    if -.48 < c.at('check') and c.at('exit') < 0:
        with c.group(opacity=c.progress(CUES['check']-.48, .45)*(1-c.progress(CUES['exit']-.7, .69))):
            area = Box(530, 782, 930, 88)
            test = GUARD.span(c, area, GUARD.find(1, 'if (weak)'))
            update = GUARD.span(c, area, GUARD.find(1, 'weak->set_progress(p)'))
            travel = min(.53, (CUES['update']-CUES['check'])/2)
            move_focus(c, test, update, c.progress(CUES['update']-travel, travel)*(1-c.progress('click', .56)),
                       color=p.red if invalid else p.gold, mark='focus')
            GUARD.draw(c, area, target=GUARD.find(1, 'if (weak)'), selection=None,
                       dim=.42 if invalid else 1.)


scene = Scene('relay', CUES['exit']+3.1, draw, cues=CUES)
