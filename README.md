# 第一赛道照片去水影变清晰

同一跑者的多张赛事照片，常有横贯画面的广告横幅、斜向平铺的品牌水印、划痕纹路。
这套脚本负责**生成之后的本地后处理**：把模型输出恢复成原片尺寸、锐化、写出标准
JPEG 容器（尺寸 / 300 DPI / sRGB / ICC），并逐张校验，让访达「显示简介」与
Windows 资源管理器「详细信息」都能正常显示。

**Windows 与 macOS 通用**：只依赖 Python 3.9+ 与 Pillow，不需要 `sips`、Swift、
bash 或 ImageMagick。

## 安装

```powershell
# Windows（PowerShell）
python -m pip install --upgrade pillow
```

```bash
# macOS（终端）
python3 -m pip install --upgrade pillow
```

## 快速开始

```
项目目录/
├── 原图/          # 赛事原片（不要改动）
├── 模型输出/      # 图像模型处理后的结果
└── result/        # 成品输出
```

```powershell
# Windows
python scripts\run_pipeline.py --input 模型输出 --original 原图 --output result
```

```bash
# macOS
python3 scripts/run_pipeline.py --input 模型输出 --original 原图 --output result
```

按文件名主干自动配对「模型输出 ↔ 原图」，恢复原片尺寸、锐化、写 300 DPI 与 sRGB，
全程只编码一次，并在写完后立刻校验。输出形如：

```
[OK]   result/A001.jpg  4000x2667 @ 300 DPI (pillow)
共 1 张：成功 1，问题 0；输出目录 result
```

## 脚本

| 脚本 | 作用 | Windows | macOS |
| --- | --- | --- | --- |
| `scripts/run_pipeline.py` | 批量全流程（推荐） | `python scripts\run_pipeline.py --input … --original … --output …` | `python3 scripts/run_pipeline.py …` |
| `scripts/postprocess.py` | 单张：缩放 + 锐化 + 元数据 | `python scripts\postprocess.py --input X --original Y --output Z` | 同左，解释器用 `python3` |
| `scripts/finalize_jpeg.py` | 只重写容器/元数据 | `python scripts\finalize_jpeg.py result --dpi 300` | 同左 |
| `scripts/verify_image.py` | 校验尺寸/DPI/色彩/解码 | `python scripts\verify_image.py result --dpi 300` | 同左 |
| `scripts/jpegtool.py` | 核心库（被上面四个调用） | — | — |
| `scripts/verify_image.swift` | 仅 macOS：ImageIO（访达同源）复核 | — | `swiftc scripts/verify_image.swift -o /tmp/verify_image && /tmp/verify_image result/A001.jpg` |
| `scripts/finalize_jpeg.sh` | 仅 macOS：旧命令兼容包装 | — | `bash scripts/finalize_jpeg.sh result 300` |

常用参数：`--dpi 300`、`--quality 92`、`--native pillow|sips`（`sips` 仅 macOS）、
`--no-verify`、`--json`。

## 自检

```powershell
python tests\smoke_test.py      # Windows
```
```bash
python3 tests/smoke_test.py     # macOS
```

会临时造一套「模拟原片 + 模拟模型输出」（目录名带中文与空格），跑完整链路并逐项
报告；全部通过说明当前平台的脚本可用。

## 说明与限制

- **不再需要 sips**：Exif 子 IFD 用 `get_ifd(0x8769)` 正确写入后，Pillow 直出的
  JPEG 已能被访达与资源管理器读到尺寸、DPI、色彩配置。`--native sips` 只用于与
  Apple 原生工具口径对齐，它会丢掉嵌入 ICC，仅保留 EXIF sRGB 标记。
- **原图只读**：成品只写 `--output`；若输出路径与原图重合，脚本拒绝执行。
- **生成能力不在本仓库**：去水印、跨照还原依赖图像编辑模型，脚本只做后处理。
- **悬空弯曲小腿**：模型常无法把护腿完整贴合弯曲弧度，保留最佳版本并如实说明。

## 许可

MIT，见 [LICENSE](LICENSE)。
