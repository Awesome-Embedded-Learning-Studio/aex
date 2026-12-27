---
name: aex-video-motion
description: 为 AEX 教学视频新建或调整 Python 镜头，表现代码选区、对象关系、计数变化或跨镜头动作时使用。
---

# 编排镜头动作

如果你要做一段动画，先写清这个动作由什么触发，观众要看见什么变化。真人科普按口播定时。编程演示按真实 OBS 录屏的无声粗剪定时，等用户录好讲解再调。缺录屏时不要用动画冒充操作，终端内容只用实测输出。

## 找到能用的示例

在 Linux 下的 AEX 仓库根目录使用带 Pillow 和 NumPy 的 Python 环境。`check` 会执行镜头脚本，只加载可信的 Python 文件。

```bash
export PYTHONPATH="$PWD/tools/animation_factory/src"
python3 -B -m animation_factory catalog effects
python3 -B -m animation_factory catalog relations
python3 -B -m animation_factory check tools/animation_factory/examples/relay.py
```

两条 `catalog` 命令分别列出动作和连线的接口。`check` 检查示例画面，不导出视频。看报告里的 `occurrences`，正常时为 `0`。查不到函数时，确认仓库版本和当前终端的 `PYTHONPATH`，不要猜参数或改公共接口。缺依赖就报告缺项。

在本集工作目录新建 `.py` 文件。按需要选取[传递与失效](../../animation_factory/examples/relay.py)、[代码选区](../../animation_factory/examples/selection.py)或[多镜头剪辑](../../animation_factory/examples/signal.py)里的写法。保留模块顶层的 `scene`，别改原示例、教程或原片。

要演示消息传递，可以把 [6 秒消息模板](assets/message.py) 复制到本集工作目录。先改 `CUES['send']` 和 `CUES['arrive']`，镜头内秒数须满足 `0 <= send < arrive < 6`。再按剩余时长调整接收者移动和到达波纹等动作。

## 把动作放到对应的词上

假设从原声第 12 秒取 4 秒，第 13.5 秒发出通知。下面的镜头在局部第 1.5 秒开始传递光点。你可以把这段保存为独立的镜头脚本：

```python
from animation_factory import Box, Scene
from animation_factory.effects import packet, route, trace

def draw(c):
    source = c.rect(Box(240, 360, 320, 160), c.theme.blue, 20)
    target = c.rect(Box(1360, 360, 320, 160), c.theme.green, 20)
    path = route(c, source, target)
    u = c.progress('send', 0.8)
    trace(c, path, u)
    if 0 < u < 1:
        packet(c, path, u)

scene = Scene('notice', 4, draw, cues={'send': 1.5})
```

`c.progress` 在 0.8 秒内从 0 变到 1。`Scene` 的 `cues` 用镜头内秒数。如果你改用 `editing.Shot`，起止时间和 `cues` 都填原片秒数，触发点就填 `13.5`，不用再减一次起点。

按因果关系选动作。撤回箭头用 `trace` 的 `release`，到达时可用 `ripple` 标记落点。框的位置或大小变化用 `morph_box`，代码选区移动用 `move_focus`，计数变化用 `rolling_number`。不需要的动作就省掉。

## 接续上一镜的状态

像传递与失效示例那样，从 `animation_factory.relations` 导入 `Link` 和 `Relations`。`Link(source, target, start=0, end=None)` 从 `start` 起生效，到 `end` 时失效。省略终点就持续有效。连线和动作共用一份 `cues`。调用 `link.draw(c)` 前用 `c.mark` 注册两端，直到线完全收回前，每帧都要注册。

用 `graph = Relations(links)` 只统计同一类连线，观察者和强持有者分开建图。`graph.count(target, c.t)` 给出当前实际数量。要在 `box` 里显示指向 `state` 的连线数量，用 `rolling_number(c, box, *graph.roll('state', c.t))`。对象是否还在取决于强持有者数量，不取决于数字滚到了哪一帧。

例如回调已通过 `weak.lock()` 拿到 `w`，应用放手后还有 `w` 持有窗口。此时强持有者从 2 个变成 1 个，只撤应用的线。等 `w` 也放手，计数才归零，窗口对象才消失。

比较前一镜末帧和后一镜首帧。同一次下载已经到 60%，下一镜就从 60% 接着画，除非确实重新开始。字幕交给平台，1080p 底部 180 像素留空。画面只标必要的词，不复写整句口播，也不加配音或配乐。

保存后按[画面和成片检查说明](../aex-video-check/SKILL.md)检查本集脚本。若动作提前或滞后，先核对原片起点和镜头内秒数。
