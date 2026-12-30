#!/usr/bin/env python3
"""像素后处理：把模型输出恢复到原片尺寸、锐化、保留 ICC、写入 300 DPI 元数据。

Windows / macOS / Linux 通用（只依赖 Pillow）：
    Windows:  python scripts\\postprocess.py --input 模型输出.jpg --original 原图.jpg --output result\\同名.jpg
    macOS:    python3 scripts/postprocess.py --input 模型输出.jpg --original 原图.jpg --output result/同名.jpg

写出的是标准 JFIF+EXIF JPEG，尺寸/DPI/色彩配置可被 Finder「显示简介」和
Windows 资源管理器「详细信息」直接读取。加 `--finalize` 可再走一遍容器收尾
（默认 Pillow 重写，macOS 可加 `--native sips` 走系统原生转码），一般不必重复。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jpegtool as jt  # noqa: E402


def main() -> int:
    jt.enable_safe_console()
    ap = argparse.ArgumentParser(description="赛事照片像素后处理（跨平台）")
    ap.add_argument("--input", required=True, help="模型输出图片")
    ap.add_argument("--original", required=True, help="对应原图，用于取尺寸与 ICC")
    ap.add_argument("--output", required=True, help="输出路径（.jpg / .png）")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--quality", type=int, default=92)
    ap.add_argument("--format", choices=["jpeg", "png"], default="jpeg",
                    help="png 仅用于中转（不写元数据），最终交付用 jpeg")
    ap.add_argument("--finalize", action="store_true",
                    help="写出后再执行一次平台原生容器收尾")
    ap.add_argument("--native", choices=["pillow", "sips"], default="pillow")
    args = ap.parse_args()

    input_path = Path(args.input)
    original_path = Path(args.original)
    output_path = Path(args.output)
    if not input_path.exists():
        print(f"找不到输入文件：{input_path}")
        return 1
    if not original_path.exists():
        print(f"找不到原图：{original_path}")
        return 1

    width, height = jt.Image.open(original_path).size
    icc = jt.read_icc(original_path)
    im = jt.open_rgb(input_path)
    im = jt.resize_sharpen(im, (width, height))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if args.format == "png":
        im.save(output_path, "PNG")
        print(f"saved {output_path} {width}x{height} (png 中转，无元数据)")
        return 0

    jt.write_jpeg(im, output_path, dpi=args.dpi, quality=args.quality, icc=icc or jt.srgb_profile_bytes())
    method = "pillow"
    if args.finalize:
        method = jt.finalize(output_path, dpi=args.dpi, quality=args.quality, native=args.native)
    print(f"saved {output_path} {width}x{height} @ {args.dpi} DPI (容器：{method})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
