# 根据口播制作和检查镜头

本指南适合已经准备好讲解内容、需要制作局部预览的创作者。请在组件库目录使用已安装组件库的 Python 环境，准备好 `ffmpeg` 和 `ffprobe`。安装方式见 [README](../README.md)。

## 选一个起点

要让标注跟着源码移动，可以复制[选区示例](../examples/selection.py)。保留模块级变量 `scene`，把 `CodeBlock` 的内容改成你的源码，再用原始行号和词语定位。修改 `scene` 的命名时间点就能调整动作时机。要表现行的增删，可以参考[双栏差异示例](../examples/diff.py)。要让几个镜头共用输出时间线，请看[信号处理示例](../examples/signal.py)。

```bash
python -m animation_factory catalog CodeBlock.find
python -m animation_factory check examples/signal.py
python -m animation_factory render examples/signal.py signal.mp4 --backend skia --fps 30
python -m animation_factory audit signal.mp4
```

`--backend skia` 需要安装 Skia 扩展，省略时使用 Pillow。调用 `check` 不需要渲染图片。`occurrences` 是发现异常的次数，`examples` 记录镜头内秒数、组件和实际位置。同一类问题只展示代表性记录。命令返回非零时，请按报告定位对应时间。

## 缩小检查范围

```bash
python -m animation_factory frame examples/selection.py selection.png --at 2.8
python -m animation_factory render examples/diff.py diff.mp4 --start .1 --end 4.1 --fps 24 --size 1280x720
```

单帧和片段的时间都从镜头开头算起。`--fps` 也接受 `30000/1001` 这样的分数。输出视频的宽高都要是正偶数。`check --stride` 接受检查间隔的帧数，增大间隔可以加快排查，但可能漏掉短暂的遮挡。

## 使用本地录音

在 `render` 命令后加 `--audio <录音路径> --audio-start <原声起点秒数>`。录音路径指向本地媒体文件，原声起点是镜头开始时对应的录音时间。如果从录音第 12 秒开始讲这一段，而预览从镜头第 2 秒开始，导出就从原声第 14 秒开始取音频。用 `audit` 复核这个片段时，传入同一个音频文件和 `--audio-start 14`。

如果原声起点或片段时长变化，请重新核对讲解和镜头的节奏。检查工具只验证片段是否取自预期的录音位置。主动安排的静止画面或留白也可能触发检查，需要结合创作意图判断。
