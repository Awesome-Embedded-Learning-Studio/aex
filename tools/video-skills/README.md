# 接手一集 AEX 教学视频

如果你要把这一集交给没看过旧对话的助手，把 `<项目目录>` 换成这一集的素材目录，把 `<本次任务>` 换成具体片段和要交付的内容。复制下面这句话给它：

> 请从 AEX 仓库根目录读 `tools/video-skills/README.md`，清点 `<项目目录>` 里的素材，接着完成 `<本次任务>`，只在授权范围内另存成果，并告诉我检查了哪一段、还有什么没确认。

接手时，先按[清点素材和确定时间](aex-video-start/SKILL.md)找到本集用的录音或录屏。要改画面，就按[编排镜头动作](aex-video-motion/SKILL.md)把变化放在讲解对应的位置。已有镜头脚本时，可以直接[检查画面和成片](aex-video-check/SKILL.md)。你可以直接读这些说明，无需安装技能。

所有命令都从 Linux 下的 AEX 仓库根目录运行。没有本集素材时，可以用仓库示例熟悉工具。不要把示例当成本集实拍或实测结果，也不要自行改动原片、教程或公共接口。

准备好 Pillow、NumPy、`ffmpeg` 和 `ffprobe` 后，运行下面的命令就能生成并检查一段 6 秒的静音预览。无需素材或设置 `PYTHONPATH`，输出文件名带时间戳，避免覆盖已有预览。

```bash
python3 -B tools/video-skills/aex-video-check/scripts/review.py tools/video-skills/aex-video-motion/assets/message.py --render "message-$(date +%s%N).mp4"
```
