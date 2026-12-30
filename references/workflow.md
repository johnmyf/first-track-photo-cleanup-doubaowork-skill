# 详细处理流程

## 目录

- [0. 环境准备（Windows / macOS）](#0-环境准备windows--macos)
- [1. 盘点与分组](#1-盘点与分组)
- [2. 提取人物共同特质](#2-提取人物共同特质)
- [3. 逐张生成（去水印 + 参照还原）](#3-逐张生成去水印--参照还原)
- [4. 一轮质检与返修](#4-一轮质检与返修)
- [5. 像素后处理](#5-像素后处理)
- [6. JPEG 元数据收尾](#6-jpeg-元数据收尾)
- [7. 校验与交付](#7-校验与交付)
- [提示词模板](#提示词模板)
- [质检清单](#质检清单)
- [已知限制与坑](#已知限制与坑)

## 0. 环境准备（Windows / macOS）

- 唯一依赖是 Pillow，两端都用同一套 Python 脚本：

  ```powershell
  python -m pip install --upgrade pillow      # Windows
  ```
  ```bash
  python3 -m pip install --upgrade pillow     # macOS
  ```

- Windows 上脚本用 `python` 调用、路径用反斜杠（PowerShell 里建议给含空格的路径加引号）；macOS 上用 `python3`。因为全是纯 Python，PowerShell 与 zsh 下的参数写法一致，不依赖 bash、sips 或 Swift。
- 先跑一次自检确认链路可用：`python tests\smoke_test.py`（Windows）/ `python3 tests/smoke_test.py`（macOS），会造测试图、跑完整流程、报告每步结果。

## 1. 盘点与分组

1. 列出项目目录内全部原图，逐张读取像素尺寸、格式、是否带 ICC。
2. 标记每张照片上的水印层级：
   - 横贯画面中部的广告横幅（品牌名 + 圆形 logo + 网点纹理）；
   - 斜向重复平铺的品牌水印 logo（品牌名 + 英文）；
   - 斜向划痕、纹路、散景干扰。
3. 标出**必须保留**的内容：号码布号码与赛事名称标识、底部紫色（或其他色）赛事横幅的全部字样与赞助商标识、背景旗帜上的赛事字样、人物面部身份。
4. 多张照片先核对是否为同一人物；混排时按人物分批，每批使用同一套参照照。一次 5 张以上同人物照片参照效果最好。

## 2. 提取人物共同特质

从最清晰、遮挡最少的参照照中确认全套穿戴，记录款式、配色、细节边饰：

- 帽子、反光墨镜、发饰；
- 上衣（背心/比赛服）图案与配色；
- 短裤；
- 手套、臂套/袖套；
- 双侧小腿套/压缩腿套（颜色、套口浅边、文字）；
- 袜子、跑鞋（颜色）。

遮挡物上沿露出的护具边缘、配色是判断被遮挡部分的关键依据。双侧同类护具必须双侧一致，不能只还原到一侧。

## 3. 逐张生成（去水印 + 参照还原）

- 工具路线：图像编辑（参考图生成）模型；背景/局部清除类任务选用支持局部清除的模型版本。模型输出像素通常被限制在约 1254×1881，请求更大分辨率不会生效，尺寸恢复交给本地后处理。
- 传入图片：待处理照作为主图；同人物最清晰的 1–2 张作为身份/服饰参照图，在提示词中标明各自用途。
- 每张单独生成，避免把不同照片的人物特征串到一起。
- 生成后先保存模型原始输出，再进入本地后处理，不要覆盖原图。

## 4. 一轮质检与返修

逐张对照原图检查：

- 广告横幅、品牌水印、划痕是否清除干净；残留斜向划痕/光斑链时，做第二轮定向局部清除（注意区分真实虚化散景与水印划痕，可裁剪原图对应位置比对）。
- 双侧小腿套/护具是否双侧齐全、款式配色与参照照一致；单侧漏判的，参照最清晰照重新生成。
- 号码布、赛事横幅字样未被改动或重绘；底部赞助商标识保留。
- 面部身份、肤色、背景未被模型改动。

## 5. 像素后处理

模型输出分辨率不足，本地统一恢复到原片尺寸并锐化。一条命令批量跑完（推荐）：

```powershell
# Windows
python scripts\run_pipeline.py --input 模型输出 --original 原图 --output result
```

```bash
# macOS
python3 scripts/run_pipeline.py --input 模型输出 --original 原图 --output result
```

单张手动处理：

```powershell
python scripts\postprocess.py --input 模型输出\A001.jpg --original 原图\A001.jpg --output result\A001.jpg
```

脚本动作：`LANCZOS` 缩回原片宽高 → `UnsharpMask(radius=1.4, percent=115, threshold=2)` 锐化 → 保留原图 ICC（原图没有 ICC 时自动嵌入标准 sRGB）→ 写 300 DPI（EXIF 282/283 用 `IFDRational(300,1)`，296=2 英寸）→ JPEG quality 92、subsampling 1。

`run_pipeline.py` 会按文件名主干（stem）自动配对「模型输出 ↔ 原图」，全程只编码一次，并在写完后立刻校验。

## 6. JPEG 元数据收尾

现在的标准容器由 Pillow 直接写出，**不需要 sips**：写入标准 JFIF(APP0) + EXIF(APP1)，IFD0 含 Orientation 与 XResolution/YResolution/ResolutionUnit，Exif 子 IFD 含 ExifVersion、ColorSpace(1=sRGB)、PixelXDimension/PixelYDimension，并嵌入 ICC。访达「显示简介」与 Windows 资源管理器「详细信息」都能正常读到尺寸与分辨率。

需要单独重写容器时：

```powershell
python scripts\finalize_jpeg.py result --dpi 300            # Windows
```
```bash
python3 scripts/finalize_jpeg.py result --dpi 300            # macOS
```

macOS 若要与 Apple 原生工具口径完全对齐，可加 `--native sips`（走系统 `sips` 转码）；注意 sips 会丢掉嵌入的 ICC，只保留 EXIF sRGB 标记，一般无需这样做。`com.apple.provenance`、`com.apple.quarantine` 是系统受管 xattr，保留即可，不影响成品。

> 易踩的坑：Exif 子 IFD 必须用 `Image.Exif().get_ifd(0x8769)` 写入，直接给顶层打 40962/40963 不会生成子目录，结果就是简介里尺寸一片空白。

## 7. 校验与交付

```powershell
python scripts\verify_image.py result --dpi 300 --expect-size <宽>x<高>     # Windows
```
```bash
python3 scripts/verify_image.py result --dpi 300 --expect-size <宽>x<高>     # macOS
```

逐张确认：尺寸与原片一致、DPI 为设定值、色彩配置为嵌入 ICC 或 EXIF sRGB、JFIF/EXIF 容器存在、整图可完整解码。加 `--json` 可出结构化报告。

macOS 想用与访达/预览同源的 ImageIO 再复核：

```bash
swiftc scripts/verify_image.swift -o /tmp/verify_image
/tmp/verify_image result/A001.jpg
```

成品全部放在独立 `result/` 目录，不改动原图与模型输出。

## 提示词模板

> 主图为待处理赛事照片；参照图为同一跑者的最清晰照片，仅用于锁定人物身份与全套穿戴。
>
> **去除：** 横贯画面中部的橙色广告横幅及其品牌名、圆形 logo；斜向重复平铺的品牌水印 logo（品牌名与英文）；斜向划痕、网点纹路等水印痕迹。
>
> **保留不动：** 号码布号码与赛事名称标识；底部赛事横幅的全部字样与赞助商标识；背景旗帜上的赛事字样；人物面部身份、发型、肤色与整体背景。
>
> **参照还原：** 被横幅遮挡的躯干、手臂、双腿及护具，按参照照还原同款背心、短裤、手套、臂套、双侧小腿套（含配色与套口边）、袜子、跑鞋；双侧同类护具必须双侧一致。
>
> 保持原构图、原人物姿态，不新增或删除赛事标识。

## 质检清单

- [ ] 广告横幅、品牌水印、斜向划痕全部清除；无残留网点/纹路。
- [ ] 双侧小腿套/护具齐全，款式、配色、套口边与参照照一致。
- [ ] 号码布号码、赛事名、底部赛事横幅字样与赞助商标识完整未改。
- [ ] 面部身份与各参照照一致；背景未被重绘。
- [ ] 输出尺寸与原片一致；300 DPI；sRGB；整图可解码。
- [ ] 成品位于 `result/`，原图未被覆盖。

## 已知限制与坑

- **悬空弯曲肢体**：抬起、弯曲的小腿，生成模型难以把护腿完整贴合弯曲弧度，多模型多轮后仍可能只覆盖外侧；保留最佳版本，向用户说明该限制，不无限重试。
- **赛事印制品牌不要误删**：号码布右下角小标、底部横幅赞助条内的品牌 logo 属于赛事印制内容，保留；只清除横跨画面的广告横幅和平铺水印。
- **`mdls` 不可靠**：沙箱内 Spotlight 索引只读时，新写文件 `mdls` 一律返回 null，不能作为文件好坏的依据；以 `verify_image.py`（或 macOS 的 `verify_image.swift`）校验结果为准。
- **`file` 命令误读**：会把 EXIF 里分辨率标签的偏移量误显示成 xresolution/yresolution 数值，属正常现象，不代表 DPI 错误。
- **Finder 缓存**：若重开简介后仍显示旧的空信息，先关闭简介窗口重新打开；必要时重启访达或注销重登，触发重新索引。
- **Windows 变体信息**：资源管理器「详细信息 → 尺寸/水平分辨率/垂直分辨率」读的正是 EXIF 282/283/296 与 PixelXDimension/PixelYDimension，四项齐全才会显示；只写 JFIF 密度不足以填满这一栏。
- **控制台编码**：Windows 默认 GBK 控制台，脚本已把不可编码字符降级，不会崩；若仍见乱码先 `chcp 65001` 或 `set PYTHONUTF8=1`。
- **`python` 打不开**：若被 Microsoft Store 别名劫持，改用 `py -3 scripts\run_pipeline.py ...`，或安装 python.org 官方版本并勾选 Add to PATH。
