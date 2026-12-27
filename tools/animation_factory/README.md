# Animation Factory

> yes even the way we make videos are open sources. you can make your agent make the videos by yourself to seek for understanding of aex

Animation Factory 是给教学视频创作者用的 Python 组件库。你可以按口播时间编排动作，在 CPU 上用 Pillow 或 Skia 渲染单帧和视频。它独立于 AEX 的 C++ 构建。

## 预览一段代码讲解

在这个目录的虚拟环境中安装组件库。视频导出和检查需要系统能找到 `ffmpeg` 和 `ffprobe`。字体自动选择使用 Fontconfig，中文画面推荐安装 Noto Sans CJK SC，代码推荐 Adwaita Mono。没有这些字体时，参见[字体配置](docs/reference.md#字体与画布)。

```bash
python -m pip install .
python -m animation_factory check examples/selection.py
python -m animation_factory frame examples/selection.py selection.png --at 2.8
python -m animation_factory render examples/selection.py selection.mp4
python -m animation_factory audit selection.mp4
```

打开生成的静音视频，可以看到选区随讲解标记出现。命令行不会覆盖已有预览，请给下一次输出换个名字。只运行你信任的镜头脚本，因为加载脚本会执行 Python 代码。

要按真实口播组织素材、选择后端或只导出片段，请看[制作与检查镜头](docs/render.md)。要查询组件和原语，请看[接口参考](docs/reference.md)，也可以运行 `python -m animation_factory catalog Camera`。用 `python -m unittest discover -s tests` 运行测试。安装可选依赖 `python -m pip install '.[skia]'` 后，可同时测试两个绘图后端。

组件库按 [MIT 许可](LICENSE) 分发。字体、编码器和你提供的素材各自适用其许可。
