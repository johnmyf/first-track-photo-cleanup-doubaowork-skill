#!/usr/bin/env python3
"""校验成品 JPEG：尺寸、DPI、色彩配置、容器结构，并确认整图可完整解码。

Windows / macOS / Linux 通用（Pillow）：
    python  scripts\\verify_image.py result\\a.jpg --dpi 300     # Windows
    python3 scripts/verify_image.py result/*.jpg --dpi 300      # macOS

macOS 想用与 Finder/预览同源的 ImageIO 再复核一遍，可额外运行：
    swiftc scripts/verify_image.swift -o /tmp/verify_image && /tmp/verify_image result/a.jpg
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jpegtool as jt  # noqa: E402


def parse_size(text: str | None) -> tuple[int, int] | None:
    if not text:
        return None
    sep = "x" if "x" in text.lower() else ","
    left, right = text.lower().split(sep, 1)
    return int(left), int(right)


def main() -> int:
    jt.enable_safe_console()
    ap = argparse.ArgumentParser(description="校验 JPEG 尺寸/DPI/色彩配置与可解码性")
    ap.add_argument("paths", nargs="+", help="要校验的图片（文件或目录）")
    ap.add_argument("--dpi", type=int, default=None, help="期望的像素密度，如 300")
    ap.add_argument("--expect-size", default=None, help="期望像素尺寸，如 4000x2667")
    ap.add_argument("--json", action="store_true", help="输出 JSON 而不是文本报告")
    args = ap.parse_args()

    expect_size = parse_size(args.expect_size)

    targets: list[Path] = []
    for raw in args.paths:
        p = Path(raw)
        if p.is_dir():
            targets.extend(sorted(x for x in p.iterdir() if x.suffix.lower() in jt.JPEG_EXTS))
        else:
            targets.append(p)
    if not targets:
        print("没有可校验的文件")
        return 1

    results = [jt.verify(p, expect_size=expect_size, expect_dpi=args.dpi) for p in targets]

    if args.json:
        import json

        print(json.dumps(results, ensure_ascii=False, indent=2, default=str))
    else:
        for item in results:
            print(jt.format_report(item))
        ok = sum(1 for r in results if r["ok"])
        print(f"\n共 {len(results)} 张，通过 {ok} 张，失败 {len(results) - ok} 张")

    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
