---
name: 第一赛道照片去水影变清晰
description: "处理同一角色/同一人物的第一赛道、马拉松等赛事照片：自动去除画面中央广告横幅、重复品牌水印 logo、斜向划痕纹路，依据多张同人物照片的共同特质相互参照、还原被水印遮挡的服饰与护具，并提升清晰度与分辨率、补齐 JPEG 尺寸/DPI/色彩配置元数据。Windows 与 macOS 通用（纯 Python + Pillow，不需要 sips、Swift 或 bash）。一次处理 5 张以上同一人物的照片效果较好。适用于去水印、去广告遮挡、局部服饰还原、照片变清晰/高分辨率、修图后资源管理器或访达简介不显示尺寸分辨率等场景。"
---

# 第一赛道照片去水影变清晰

## 运行环境（Windows / macOS 通用）

| 项目 | 要求 |
| --- | --- |
| 操作系统 | Windows 10/11、macOS 12+（Linux 亦可） |
| Python | 3.9 及以上（Windows 用 `python`，macOS 用 `python3`） |
| 依赖 | `Pillow`（唯一第三方依赖） |
| 不需要 | `sips`、Swift、bash、ImageMagick、exiftool |

一次性准备（只需做一次）：

```powershell
# Windows PowerShell
python -m pip install --upgrade pillow
```

```bash
# macOS
python3 -m pip install --upgrade pillow
```

图像生成、参考图编辑那几步由 Agent 侧的图像模型完成，与本地系统无关；本 Skill 里的脚本只负责**本地像素后处理 + 元数据写标准 + 校验**，所以两端行为完全一致。

## 目录结构

- `scripts/jpegtool.py` — 核心库：缩放锐化、标准 JFIF+EXIF 写出、校验逻辑
- `scripts/run_pipeline.py` — **主入口**，一条命令跑完「尺寸恢复 → 锐化 → 元数据 → 校验」
- `scripts/postprocess.py` — 单张像素后处理（需要手动控制某一张时用）
- `scripts/finalize_jpeg.py` — 容器/元数据收尾（批量或单张）
- `scripts/verify_image.py` — 校验尺寸、DPI、色彩配置、整图可解码
- `scripts/verify_image.swift` — 仅 macOS：用 ImageIO（Finder 同源）再复核一遍，可选
- `scripts/finalize_jpeg.sh` — 仅 macOS：旧命令的兼容包装，内部仍调用 `finalize_jpeg.py`
- `tests/smoke_test.py` — 自检：造测试图跑完整链路，两端都能运行

## 处理流程

详细步骤、提示词模板与质检清单见 [references/workflow.md](references/workflow.md)。

1. **盘点与归类**：列出原图、读取尺寸；区分「要去除」的广告/水印/划痕与「必须保留」的号码布、赛事标识、底部赛事横幅；多张照片按同一人物分组。
2. **提取共同特质**：从最清晰的参照照确认人物全套穿戴（帽子、墨镜、背心、短裤、手套、臂套、双侧小腿套、袜子、跑鞋）的款式、配色与套口边。
3. **逐张生成**：用图像编辑工具以「待处理照 + 同人物参照照」多图参照，去除广告横幅/品牌水印/划痕，按参照还原被遮挡部分；锁定号码布、赛事横幅与面部身份。模型输出另存到独立目录（如 `模型输出/`），不要覆盖原图。
4. **一轮质检**：逐张对照原图检查残留划痕与双侧护具一致性；不合格的定向二次处理。
5. **像素与元数据（一条命令）**：按文件名主干把模型输出和原图配对，恢复原片尺寸、锐化、写 300 DPI 与 sRGB，并逐张校验。

   ```powershell
   # Windows PowerShell
   python scripts\run_pipeline.py --input 模型输出 --original 原图 --output result
   ```

   ```bash
   # macOS
   python3 scripts/run_pipeline.py --input 模型输出 --original 原图 --output result
   ```

6. **单张返修时**用 `postprocess.py`，同一张图不重复跑（每次都会重编码一次）：

   ```powershell
   python scripts\postprocess.py --input 模型输出\A001.jpg --original 原图\A001.jpg --output result\A001.jpg
   ```

7. **校验与交付**：`run_pipeline.py` 已内置逐张校验；也可单独复查：

   ```powershell
   python scripts\verify_image.py result --dpi 300 --expect-size <宽>x<高>
   ```

   macOS 想用与访达/预览同源的 ImageIO 再确认一次：

   ```bash
   swiftc scripts/verify_image.swift -o /tmp/verify_image
   /tmp/verify_image result/A001.jpg
   ```

## 命令速查

| 目的 | Windows | macOS |
| --- | --- | --- |
| 批量全流程（推荐） | `python scripts\run_pipeline.py --input 模型输出 --original 原图 --output result` | `python3 scripts/run_pipeline.py --input 模型输出 --original 原图 --output result` |
| 单张像素处理 | `python scripts\postprocess.py --input X --original Y --output Z` | `python3 scripts/postprocess.py ...` |
| 容器收尾 | `python scripts\finalize_jpeg.py result --dpi 300` | `python3 scripts/finalize_jpeg.py result --dpi 300` |
| 校验 | `python scripts\verify_image.py result --dpi 300` | `python3 scripts/verify_image.py result --dpi 300` |
| 自检 | `python tests\smoke_test.py` | `python3 tests/smoke_test.py` |

## 关键说明

- **只依赖 Pillow**：尺寸、DPI（EXIF 282/283/296）、像素尺寸（Exif IFD 40962/40963）、sRGB（ColorSpace=1）与 ICC 都由 Python 直接写，写出的是标准 JFIF+EXIF 容器，访达「显示简介」和 Windows 资源管理器「详细信息」都能读到。**不再需要 sips 收尾**，也不需要 Swift 才能校验。
- **元数据要点**：Exif 子 IFD 必须用 `get_ifd(0x8769)` 写入，直接给顶层打标签不会生成子目录，这正是过去某些 Pipeline 写出的图「简介里一片空白」的原因。
- **原图不动**：成品只写 `--output` 目录；若输出路径与原图重合，脚本会拒绝执行并提示。
- **单次编码**：`run_pipeline.py` 全程只编码一次 JPEG，避免反复重编码掉画质。
- **可选原生路径**：macOS 需要与 Apple 原生工具口径完全对齐时，可加 `--native sips`；代价是 sips 会丢掉嵌入的 ICC，只保留 EXIF sRGB 标记。

## 关键约束（务必遵守）

- **双侧同类护具必须双侧一致**：先从参照照（遮挡物上沿露出的边、配色、款式）确认，不能凭单张漏判成单侧佩戴。
- **赛事印制内容不删**：号码布号码与赛事名、底部赛事横幅的全部字样及其赞助商标识、背景旗帜上的赛事字样，属于赛事印制，保留不动。
- **悬空弯曲肢体还原受限**：抬起/弯曲的小腿，模型可能无法把护腿完整贴合弯曲弧度；保留最佳版本并如实告知用户，不无限重试。
- **不要用 `mdls` 判断文件好坏**：Spotlight 索引只读时新写文件一律返回 null；以 `verify_image.py`（或 macOS 的 `verify_image.swift`）结果为准。
- **Windows 控制台编码**：脚本已把输出降级为替代字符，不会因控制台不支持中文而崩溃；出现乱码时先 `chcp 65001` 或 `set PYTHONUTF8=1`。

## 已知限制

- 图像生成质量取决于参照照数量与清晰度，5 张以上同人物照片效果最好；脚本只做后处理，不参与生成。
- 若系统装了 Microsoft Store 版 Python 别名导致 `python` 打开应用商店，改用 `py -3 scripts\run_pipeline.py ...`。
