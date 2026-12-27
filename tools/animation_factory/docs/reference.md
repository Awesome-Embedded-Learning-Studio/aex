# Animation Factory 接口参考

本页供编写镜头脚本或查询组件参数的创作者查阅。文中的模块名均相对于 `animation_factory`。`python -m animation_factory catalog --json` 输出可搜索的符号、调用签名和说明。名称可以包含模块前缀，例如 `widgets.pointer` 是鼠标，`diagrams.pointer` 是关系箭头。

## 字体与画布

`Fonts` 接受四个 `Face(path, index)`，按顺序为正文 `body`、标题 `head`、代码 `mono` 和粗体代码 `bold`。`index` 是字体集合内的字面编号，默认从零开始。`Fonts.system()` 优先询问 Fontconfig，找不到时尝试 DejaVu。系统替代字体不保证包含中文字形。明确指定文件和字面编号可以避免不同电脑选择不同字体。Skia 在 CPU 上绘制简单字串，按 Pillow 测得的整段宽度调整横向比例，不保证与 Pillow 的字距、复杂文字塑形或每个像素相同。

`Scene(name, duration, draw, cues=..., theme=..., fonts=..., width=..., height=...)` 持有镜头描述。`duration` 和 `cues` 使用镜头局部秒数。`scene.frame(t)` 创建新的 `Canvas`，调用 `draw(c)`，按图层稳定排序，再返回绘制指令。调用者应把时间作为输入，避免在绘制函数内递增计数器或读取未固定的随机状态。`c.at('cue')` 是距指定时间点的有符号秒数，`c.progress('cue', duration)` 在区间内平滑地从零过渡到一。

`Box(x, y, w, h)` 用左上角和宽高描述区域。`anchor(u, v)` 用宽高的比例定位点，`center` 返回中心坐标，`inset(dx, dy)` 收缩边界，负值向外扩。画布默认是 1920 × 1080 逻辑像素，原点在左上方。改变输出大小时，画面保持比例并居中，空白区域使用背景色。

`c.text(text, x, y, size, color, font=..., align=..., max_width=...)` 的 `y` 表示视觉中线。对齐方式为 `left`、`center` 或 `right`。返回的框表示排版占位，不等同于字形墨迹。`measure()` 在局部坐标中测量文字。`rect`、`gradient`、`circle`、`line`、`polygon` 和 `image` 接受同一套逻辑坐标。颜色用 `#RRGGBB`，透明度在 `group()` 中设置。

`with c.group(...)` 创建局部作用域。`scale` 和顺时针角度 `angle` 围绕 `origin` 生效，再平移 `x`、`y`。`opacity` 逐条作用于绘制指令，重叠处可能叠加。`clip=Box(...)` 和 `radius` 指定圆角裁剪，可在未旋转的外层裁剪，再旋转内层内容。`z` 是相对于父层的绘制顺序。`theme` 接受新的 `Theme`，退出作用域恢复旧值。`c.mark(name, box)` 将局部框注册成世界坐标锚点，名字在同一帧内唯一。

## 排版与标注

`layout.row` 和 `column` 在框内分配水平或垂直轨道。整数代表等分数量，序列中的数值代表固定尺寸，`fr(weight)` 按权重分配剩余空间。`grid` 返回按行排列的单元格。`align`、`stack` 处理对齐和叠放。`wrap_text` 输出换行结果，`paragraph` 绘制段落并在高度不够时报告所需尺寸。

`annotations` 提供 `Path.cubic`、`arrow`、`underline`、`highlight`、`ring`、`bracket`、`spotlight` 和 `shadow`。`Path.at(p)` 按累计路径长度返回点。`rich_text` 将多个 `TextRun` 放在同一行。`connect(c, source, target)` 在世界坐标中连接两个已注册锚点，目标不存在时抛出异常。`dangling=True` 明确表示已失效的关系，仍需保留目标占位框。

## 时间与摄像机

`motion.Timeline` 用 `cue()` 定义时间点，`add()` 将相对动作放到指定时刻，`compile()` 生成按属性索引的 `Schedule`。`plan.at(t)` 返回此时的各项属性，`value(name, t, default)` 查询单项。输入为秒，合成时取到纳秒。相同属性的两段动作可以首尾相接，不能重叠或同时开始。时间区间之间保持最近的值。离散 `state()` 在首次写入前不存在，连续 `tween()` 在首次写入之前取起始值。

`keyframes` 指定多组时间和值。连续插值支持数值、数值元组、颜色、`Box` 和 `Camera`。`linear`、`smooth`、`ease_in`、`ease_out` 和 `spring` 决定速度变化，弹性曲线可以越过终点。`sequence` 顺序播放，`parallel` 同时播放，`stagger` 错开起点，`delay` 和 `wait` 增加等待，`repeat` 和 `reverse` 重排局部时间。`fade_in`、`fade_out`、`slide`、`wipe` 返回作用域，`typewriter` 按 Unicode 码点返回前缀。

`Camera(viewport)` 创建固定视口。`focus`、`pan`、`zoom`、`follow`、`restore` 返回新姿态，`apply(c)` 应用裁剪和变换，`project(box)` 返回裁剪前的投影区域。推近时仍按原始字号计算位置和换行。

`editing.Shot` 的 `start`、`end` 和命名时间点均为原录音秒数，区间左闭右开。`shot.scene(draw)` 把时间点换算成局部秒数。`Edit.load` 接受含 `fps` 和 `shots` 的 JSON。每条记录使用 `name`、`take`、`start`、`end` 和可选的 `cues`。`Edit.locate(frame)` 返回原录音时间、局部时间和输出时间。`compose` 按指定帧率拼接画面，音轨另行处理。

## 代码、界面与图解

`code.CodeBlock` 的 `rows` 接受原始行号、`code.Span` 或空白占位 `None`。行号从一开始，列按原始字符从零开始，右端不包含。`find(line, text, occurrence=1)` 按原行定位非重叠的第几次出现。`span(c, box, target)` 返回选区。`cpp` 和 `python` 采用单行词法着色，不识别跨行语义，`text` 用于纯文本。`Terminal` 保留原输出行号，`CodeDiff` 对齐前后版本。

`ExplainCode` 和 `ExplainDiagnostic` 组合源码或终端、目标、选区、标注和摄像机。传 `annotation=None` 可去除默认划线。自定义标注接收画布、局部选区、进度和颜色。自定义摄像机接收画布、视口和目标框，返回 `Camera`。`draw` 返回投影框，传 `mark='focus'` 时额外注册检查目标。

`widgets` 支持卡片、窗口、按钮、输入框、鼠标、通知、进度条、旋转等待图标和滚动列表。`ActionRow` 和 `ProgressDialog` 可替换内部绘制函数。`diagrams` 支持内存块与栈、指针、流程节点、分支、自环、里程碑、生命周期和线程泳道。`presentation` 提供章节标题、说明条、左右比较区域、折线、条形和圆弧。图表接受调用方提供的数值，不会自行生成测量数据。

## 媒体和检查

`media.preview` 返回 RGB 图像。`embed` 接受图片、图片路径，或带时间 `t` 的视频路径。`crop` 使用源像素整数坐标。`contain` 等比完整显示，`cover` 居中裁满，`stretch` 拉伸。`video_frame` 适合定位单帧，每次请求都会调用 FFmpeg。

`media.export` 对 `[start,end)` 内每个帧起点求值，`audio_start` 是镜头零点对应的原声秒数。输出为 H.264、`yuv420p`，声音可选 AAC。默认不覆盖已有文件，成功前不替换目标。`cache_dir` 启用按镜头缓存，需指定 `version`。输入文件使用 `dependencies` 显式声明，绘制函数、外部状态或渲染环境变化时也需更新版本标识。

`checks.check_scene` 检查文字墨迹边界、字号、文字重叠、部分实色遮挡、实色对比度和指定目标。`tag='crop'` 只用于允许裁掉的外围文字。检查不推断图像或渐变后的实际对比度，不能排除所有图形遮挡和文字缺字。`audit_video` 面向本工具导出的 MP4，检查解码、黑帧、长时间静止、静音和时长。有原声时通过三个窗口的波形相关性估算偏移。它不能判断某个词是否在合适的时刻划线。
