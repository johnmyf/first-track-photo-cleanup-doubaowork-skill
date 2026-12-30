#!/usr/bin/env python3
"""一条命令跑完「缩放锐化 → 标准容器 → 校验」，Windows / macOS 通用。

    Windows:  python  scripts\\run_pipeline.py --input 模型输出 --original 原图 --output result
    macOS:    python3 scripts/run_pipeline.py --input 模型输出 --original 原图 --output result

按文件名主干（stem）在 `--original` 目录里找对应原图，取它的尺寸与 ICC；
成品写入 `--output`，原图与模型输出都不改动。全程只编码一次 JPEG，避免二次压缩。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jpegtool as jt  # noqa: E402


def index_by_stem(directory: Path) -> dict[str, Path]:
    table: dict[str, Path] = {}
    for p in sorted(directory.iterdir()):
        if p.is_file() and p.suffix.lower() in jt.IMAGE_EXTS:
            table.setdefault(p.stem, p)
    return table


def encode_with_sips(im, dst: Path, dpi: int, quality: int, sips: str, icc: bytes | None = None) -> bool:
    """PNG 中转 → sips 一次编码成 JPEG；失败返回 False 交给 Pillow 兜底。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".sips-src.", suffix=".png", dir=str(dst.parent))
    jt.os.close(fd)
    png = Path(tmp_name)
    out = dst.with_name(dst.stem + ".sipsout.jpg")
    try:
        png_kwargs = {"icc_profile": icc} if icc else {}
        im.save(png, "PNG", **png_kwargs)
        proc = subprocess.run(
            [
                sips, "-s", "format", "jpeg",
                "-s", "formatOptions", str(int(quality)),
                "-s", "dpiWidth", str(int(dpi)),
                "-s", "dpiHeight", str(int(dpi)),
                str(png), "--out", str(out),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
            return False
        jt.os.replace(out, dst)
        return True
    except Exception:
        return False
    finally:
        if png.exists():
            png.unlink()
        if out.exists() and out != dst:
            out.unlink()


def main() -> int:
    jt.enable_safe_console()
    ap = argparse.ArgumentParser(description="赛事照片后处理流水线（跨平台）")
    ap.add_argument("--input", required=True, help="模型输出目录（或单张文件）")
    ap.add_argument("--original", required=True, help="原图目录")
    ap.add_argument("--output", required=True, help="成品输出目录")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--quality", type=int, default=92)
    ap.add_argument("--native", choices=["pillow", "sips"], default="pillow",
                    help="pillow=全平台一致（默认，嵌入 ICC）；sips=仅 macOS，走系统原生转码")
    ap.add_argument("--no-verify", action="store_true", help="跳过最后一步校验")
    ap.add_argument("--json", action="store_true", help="输出 JSON 报告")
    args = ap.parse_args()

    input_path = Path(args.input)
    original_dir = Path(args.original)
    output_dir = Path(args.output)
    if not input_path.exists():
        print(f"找不到输入：{input_path}")
        return 1
    if not original_dir.is_dir():
        print(f"原图目录不存在：{original_dir}")
        return 1

    originals = index_by_stem(original_dir)
    if input_path.is_file():
        inputs = [input_path]
    else:
        # 同名不同后缀（如 x.png 与 x.jpg 并存）只取一个，避免同一个成品被写两次
        seen: set[str] = set()
        inputs = []
        for p in sorted(input_path.iterdir()):
            if p.is_file() and p.suffix.lower() in jt.IMAGE_EXTS and p.stem not in seen:
                seen.add(p.stem)
                inputs.append(p)
    if not inputs:
        print(f"{input_path} 下没有图片")
        return 1

    sips = jt.find_sips()
    use_sips = args.native == "sips"
    if use_sips and not sips:
        print("当前平台没有可用的 sips，请改用 --native pillow")
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    records = []

    for src in inputs:
        record = {"input": str(src), "status": "ok", "method": "sips" if use_sips else "pillow"}
        original = originals.get(src.stem)
        if original is None:
            record.update(status="error", message="原图目录里找不到同名文件（按文件名主干匹配）")
            records.append(record)
            continue

        dst = output_dir / f"{src.stem}.jpg"
        try:
            if dst.resolve() == original.resolve():
                raise RuntimeError("输出路径与原图相同，已跳过以免覆盖原图")
            width, height = jt.Image.open(original).size
            icc = jt.read_icc(original) or jt.srgb_profile_bytes()
            im = jt.resize_sharpen(jt.open_rgb(src), (width, height))

            wrote = use_sips and encode_with_sips(im, dst, args.dpi, args.quality, sips, icc)
            if not wrote:
                record["method"] = "pillow"
                jt.write_jpeg(im, dst, dpi=args.dpi, quality=args.quality, icc=icc)

            record["output"] = str(dst)
            record["size"] = [width, height]
            if not args.no_verify:
                check = jt.verify(dst, expect_size=(width, height), expect_dpi=args.dpi)
                record["verify"] = check
                if not check["ok"]:
                    record["status"] = "warn"
                    record["message"] = "; ".join(check["problems"])
        except Exception as exc:  # noqa: BLE001
            record.update(status="error", message=str(exc))
        records.append(record)

    jt.clean_dir(output_dir)

    if args.json:
        print(json.dumps(records, ensure_ascii=False, indent=2, default=str))
        return 0 if all(r["status"] == "ok" for r in records) else 1

    for rec in records:
        if rec["status"] == "ok":
            size = rec.get("size")
            size_txt = f"{size[0]}x{size[1]}" if size else "?"
            print(f"[OK]   {rec.get('output', rec['input'])}  {size_txt} @ {args.dpi} DPI ({rec['method']})")
        else:
            print(f"[{rec['status'].upper():5}] {rec['input']}  {rec.get('message', '')}")

    ok = sum(1 for r in records if r["status"] == "ok")
    bad = len(records) - ok
    print(f"\n共 {len(records)} 张：成功 {ok}，问题 {bad}；输出目录 {output_dir}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
