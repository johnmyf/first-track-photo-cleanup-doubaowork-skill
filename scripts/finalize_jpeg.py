#!/usr/bin/env python3
"""JPEG 容器收尾：把图片重写成标准 JFIF+EXIF 容器，保证尺寸/DPI/色彩配置可读。

Windows / macOS / Linux 通用：
    python  scripts\\finalize_jpeg.py result --dpi 300     # Windows
    python3 scripts/finalize_jpeg.py result --dpi 300     # macOS

收尾方式：
- 默认 `--native pillow`：Pillow 重写成标准 JFIF+EXIF 容器，Windows / macOS / Linux 完全一致，
  并嵌入 ICC。
- `--native sips`：仅 macOS，走系统 `sips` 原生转码（与 Finder 同一套 ImageIO 写出流程），
  但会丢掉嵌入的 ICC，只保留 EXIF sRGB 标记。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jpegtool as jt  # noqa: E402


def collect(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    files = [p for p in sorted(target.iterdir()) if p.is_file() and p.suffix.lower() in jt.JPEG_EXTS]
    return files


def main() -> int:
    jt.enable_safe_console()
    ap = argparse.ArgumentParser(description="JPEG 标准容器收尾（跨平台）")
    ap.add_argument("target", help="图片文件或图片目录")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--quality", type=int, default=92)
    ap.add_argument("--native", choices=["pillow", "sips"], default="pillow")
    args = ap.parse_args()

    target = Path(args.target)
    if not target.exists():
        print(f"路径不存在：{target}")
        return 1
    if args.native == "sips" and not jt.find_sips():
        print("当前平台没有可用的 sips，请改用 --native pillow")
        return 1

    files = collect(target)
    if not files:
        print(f"{target} 下没有 JPEG 文件")
        return 1

    failed = 0
    for f in files:
        try:
            method = jt.finalize(f, dpi=args.dpi, quality=args.quality, native=args.native)
            print(f"finalized ({method}): {f}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"failed: {f} -> {exc}")
    if target.is_dir():
        jt.clean_dir(target)
    print(f"done: {target} (@ {args.dpi} DPI, {len(files) - failed}/{len(files)} 成功)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
