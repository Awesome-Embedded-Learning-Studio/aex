---
name: aex-video-check
description: 检查 AEX 教学视频的镜头布局、导出新预览、复核已有 MP4 或排查画面与原声错位时使用。
---

# 检查画面和成片

如果你要验看一段镜头，先做自动检查，再抽看有疑问的几秒。在 Linux 下的 AEX 仓库根目录运行命令，无需设置 `PYTHONPATH`。Python 环境需要 Pillow 和 NumPy。检查视频还要能运行 `ffmpeg` 和 `ffprobe`。

## 检查镜头脚本

脚本会加载并执行 Python。把 `<镜头.py>` 换成可信的镜头文件，文件顶层必须定义 `scene`，类型为 `Scene`。没有本集脚本时，可以用 `tools/animation_factory/examples/relay.py` 熟悉命令。

```bash
python3 -B tools/video-skills/aex-video-check/scripts/review.py "<镜头.py>" --stride 1 --bottom 180 --fps 30
```

不带 `--render` 或 `--movie` 时只查画面，不生成视频。这里按每秒 30 帧逐帧检查，1080p 底部给平台字幕留 180 像素。按实际帧率调整 `--fps`。试改时可以用 `--stride 5` 每隔 5 帧检查一次，交付前改回 `1`，以免漏掉短暂遮挡。

脚本把绘图指令投影到画布上，检查图文边界是否进入底部字幕区。即使传了 `--movie`，这项检查仍取自脚本，不能保证已有 MP4 与脚本逐像素一致。

## 导出预览或复核已有视频

按需要选一条命令。把 `<新预览.mp4>` 换成尚不存在的输出路径，或把 `<已有视频.mp4>` 换成和脚本对应的成片。不要覆盖原片。两种模式不能同时选。

```bash
python3 -B tools/video-skills/aex-video-check/scripts/review.py "<镜头.py>" --render "<新预览.mp4>" --bottom 180 --fps 30
```

```bash
python3 -B tools/video-skills/aex-video-check/scripts/review.py "<镜头.py>" --movie "<已有视频.mp4>" --bottom 180 --fps 30
```

有真人原声时，在所选命令末尾加 `--audio "<录音文件>" --audio-start 12`。把 `<录音文件>` 换成本地原声路径，把 `12` 换成视频开头对应的原声秒数。若音轨拼接了多段原声，为每段分别提供对应的镜头脚本、视频片段和原声起点来核对。OBS 无声粗剪不传录音参数，不补配音或配乐。

成功时命令返回 `0`，只有 `--render` 会新建视频。返回非零就读报错。缺依赖时报告缺项，输出重名时另取文件名。画面异常时按报告的时间和组件定位，检查文字越界或遮挡。遇到黑帧、长时间静止或声音异常，回到相应片段确认原因。修正后用相同条件重查，不要放宽检查来消除报错。

## 只抽看需要判断的片段

自动检查不能判断讲到哪个词时该动。若有本地 `read_video`，用 `file_path` 指定视频，用 `start_seconds` 和 `end_seconds` 限定切点前后几秒。先用 `frame_count=4` 和 `max_side=432` 抽看。比较前后镜头的进度、计数和对象关系，确认没有无故倒退或重置。检查标注是否跟上口播，避免在画面上重复整句讲解。

需要核对口播时，可用 `read_audio` 读取同一小段录音，或给 `read_video` 传 `audio="transcript"`。每次取音频最多 60 秒。转写中的术语和代码名要对照原声与源码。没有这些工具就给出待人工核对的秒数，不要把自动检查当成完整观看。

交接时说明检查的是哪份脚本和视频、覆盖了哪些时间、哪些问题还没确认。只做了脚本检查时，明确说明没查成片。不要自行改原片、教程或公共接口。
