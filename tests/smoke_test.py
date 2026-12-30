#!/usr/bin/env python3
"""跨平台自检：在 Windows / macOS / Linux 上都能跑，验证脚本链路是否可用。

    Windows:  python  tests\\smoke_test.py
    macOS:    python3 tests/smoke_test.py

流程：临时目录里造「模拟原片 + 模拟模型输出」（含中文与空格目录名）→ 跑
run_pipeline.py（Pillow 路径，即 Windows 实际路径）→ 校验尺寸/DPI/色彩配置 →
再跑 postprocess.py / finalize_jpeg.py 单步脚本。任一环节失败即非零退出。
"""

from __future__ import annotations

import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
PY = sys.executable


def build_fixtures(root: Path) -> tuple[Path, Path]:
    from PIL import Image, ImageDraw, ImageFilter

    random.seed(20261230)
    original_dir = root / "原图 素材"
    model_dir = root / "模型 输出"
    original_dir.mkdir(parents=True)
    model_dir.mkdir(parents=True)

    canvas = Image.new("RGB", (2400, 1600), (120, 140, 160))
    draw = ImageDraw.Draw(canvas)
    for _ in range(60):
        x, y = random.randint(0, 2400), random.randint(0, 1600)
        draw.ellipse([x, y, x + random.randint(30, 180), y + random.randint(30, 180)],
                     fill=(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)))
    draw.rectangle([0, 640, 2400, 800], fill=(230, 120, 30))
    canvas = Image.blend(canvas, Image.effect_noise((2400, 1600), 20).convert("RGB"), 0.12)

    icc = None
    try:
        from PIL import ImageCms

        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    except Exception:
        pass

    save_kwargs = {"quality": 95, "dpi": (72, 72)}
    if icc:
        save_kwargs["icc_profile"] = icc
    canvas.save(original_dir / "跑者 01.jpg", **save_kwargs)

    # 模型输出：低分辨率 + 轻微模糊，模拟生成结果
    model = canvas.resize((1002, 668), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6))
    model.save(model_dir / "跑者 01.jpg", quality=88)
    return original_dir, model_dir


def run(args: list[str], expect_ok: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run([PY, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = proc.returncode == 0
    if ok != expect_ok:
        print(f"  命令失败：{' '.join(args)}\n  stdout={proc.stdout}\n  stderr={proc.stderr}")
    return proc


def main() -> int:
    sys.path.insert(0, str(SCRIPTS))
    import jpegtool as jt

    print(f"Python {sys.version.split()[0]} / 平台 {sys.platform} / Pillow {jt.Image.__version__ if hasattr(jt.Image,'__version__') else '?'}")
    print(f"sips 可用：{bool(jt.find_sips())}")

    root = Path(tempfile.mkdtemp(prefix="skill-smoke-"))
    failures: list[str] = []
    try:
        original_dir, model_dir = build_fixtures(root)
        out_dir = root / "成品 结果"

        print("[1/4] run_pipeline.py（默认 Pillow 容器）")
        proc = run([
            str(SCRIPTS / "run_pipeline.py"),
            "--input", str(model_dir),
            "--original", str(original_dir),
            "--output", str(out_dir),
            "--json",
        ])
        if proc.returncode != 0:
            failures.append("run_pipeline 未成功")
        else:
            records = json.loads(proc.stdout)
            if not records or records[0]["status"] != "ok":
                failures.append(f"run_pipeline 结果异常：{records}")
            else:
                out = Path(records[0]["output"])
                check = jt.verify(out, expect_size=(2400, 1600), expect_dpi=300)
                if not check["ok"]:
                    failures.append(f"成品校验未通过：{check['problems']}")
                else:
                    print(f"      OK {out.name} {check['size']} DPI={check['dpi']} ICC={check['icc']}")

        print("[2/4] verify_image.py --json")
        proc = run([str(SCRIPTS / "verify_image.py"), str(out_dir), "--dpi", "300", "--json"])
        if proc.returncode != 0:
            failures.append("verify_image 报告失败")
        else:
            data = json.loads(proc.stdout)
            print(f"      通过 {sum(1 for d in data if d['ok'])}/{len(data)}")

        print("[3/4] postprocess.py 单张")
        single = root / "单张.jpg"
        proc = run([
            str(SCRIPTS / "postprocess.py"),
            "--input", str(model_dir / "跑者 01.jpg"),
            "--original", str(original_dir / "跑者 01.jpg"),
            "--output", str(single),
        ])
        if proc.returncode != 0 or not single.exists():
            failures.append("postprocess 未产出文件")
        else:
            check = jt.verify(single, expect_size=(2400, 1600), expect_dpi=300)
            if not check["ok"]:
                failures.append(f"postprocess 成品校验未通过：{check['problems']}")

        print("[4/4] finalize_jpeg.py 目录模式")
        proc = run([str(SCRIPTS / "finalize_jpeg.py"), str(out_dir), "--dpi", "300"])
        if proc.returncode != 0:
            failures.append("finalize_jpeg 失败")

        if jt.find_sips():
            print("[附加] macOS 原生 sips 路径")
            sips_out = root / "成品 sips"
            proc = run([
                str(SCRIPTS / "run_pipeline.py"),
                "--input", str(model_dir),
                "--original", str(original_dir),
                "--output", str(sips_out),
                "--native", "sips",
            ])
            if proc.returncode != 0:
                failures.append("sips 路径失败")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    if failures:
        print("失败：" + "；".join(failures))
        return 1
    print("全部通过：脚本链路在当前平台可用")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
