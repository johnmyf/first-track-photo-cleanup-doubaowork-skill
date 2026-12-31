#!/usr/bin/env python3
"""跨平台 JPEG 处理核心库：macOS / Windows / Linux 同一套代码。

职责：
- 像素：LANCZOS 缩回原片尺寸 + UnsharpMask 锐化
- 容器：写出标准 JFIF(APP0) + EXIF(APP1) 的 JPEG，EXIF 内含像素尺寸、
  分辨率(DPI)、色彩空间(sRGB)，并嵌入 ICC
- 收尾：macOS 上若存在系统 `sips`，可选走原生转码；其他平台走 Pillow
- 校验：读回尺寸、DPI、色彩配置并完整解码，逐项报告

依赖：Pillow（Windows: `pip install pillow`；macOS: `python3 -m pip install pillow`）
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageFilter
from PIL.TiffImagePlugin import IFDRational

# Pillow 9/10/11/12/13 都能用的重采样常量
RESAMPLE = getattr(getattr(Image, "Resampling", Image), "LANCZOS", 1)

JPEG_EXTS = (".jpg", ".jpeg", ".jpe", ".jfif")
IMAGE_EXTS = JPEG_EXTS + (".png", ".webp", ".tif", ".tiff", ".bmp")

# EXIF 标签号
TAG_ORIENTATION = 274
TAG_XRES = 282
TAG_YRES = 283
TAG_RESUNIT = 296
TAG_EXIF_IFD = 0x8769
TAG_EXIF_VERSION = 36864
TAG_COLOR_SPACE = 40961
TAG_PIXEL_X = 40962
TAG_PIXEL_Y = 40963


def enable_safe_console() -> None:
    """Windows 控制台默认 GBK/CP1252，直接 print 中文可能抛 UnicodeEncodeError。

    保留控制台原编码，只把编码失败降级为替代字符，避免脚本中途崩溃。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


def python_cmd() -> str:
    """文档/提示里展示当前平台的解释器名。"""
    return "python" if os.name == "nt" else "python3"


def find_sips() -> str | None:
    """仅 macOS 存在 `sips`；其他平台返回 None。"""
    if sys.platform != "darwin":
        return None
    return shutil.which("sips")


def _tmp_path_in(directory: Path, stem: str, suffix: str) -> Path:
    fd, name = tempfile.mkstemp(prefix=f".{stem}.", suffix=suffix, dir=str(directory))
    os.close(fd)
    os.unlink(name)
    return Path(name)


def open_rgb(path: str | os.PathLike) -> Image.Image:
    with Image.open(path) as im:
        im.load()
        return im.convert("RGB")


def read_icc(path: str | os.PathLike) -> bytes | None:
    try:
        with Image.open(path) as im:
            return im.info.get("icc_profile")
    except Exception:
        return None


def srgb_profile_bytes() -> bytes | None:
    """没有原图 ICC 时，生成一个标准 sRGB 描述文件嵌入，保证色彩配置不为空。"""
    try:
        from PIL import ImageCms

        return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    except Exception:
        return None


def resize_sharpen(
    im: Image.Image,
    size: tuple[int, int],
    radius: float = 1.4,
    percent: int = 115,
    threshold: int = 2,
) -> Image.Image:
    if im.size != tuple(size):
        im = im.resize(tuple(size), RESAMPLE)
    return im.filter(ImageFilter.UnsharpMask(radius=radius, percent=percent, threshold=threshold))


def build_exif(width: int, height: int, dpi: int) -> bytes:
    """写出 macOS ImageIO / Windows 资源管理器都能读到的完整元数据。

    IFD0: Orientation、XResolution/YResolution/ResolutionUnit
    Exif IFD: ExifVersion、ColorSpace(1=sRGB)、PixelXDimension/PixelYDimension
    缺了 Exif IFD 的尺寸字段，Finder「显示简介」和 Windows「详细信息」会显示空白。
    """
    exif = Image.Exif()
    exif[TAG_ORIENTATION] = 1
    exif[TAG_XRES] = IFDRational(int(dpi), 1)
    exif[TAG_YRES] = IFDRational(int(dpi), 1)
    exif[TAG_RESUNIT] = 2  # 2 = 英寸
    # Exif 子 IFD 必须通过 get_ifd 写入；直接赋顶层键不会生成子目录，
    # 结果就是 Finder / Windows 读不到 PixelXDimension 等字段。
    sub = exif.get_ifd(TAG_EXIF_IFD)
    sub[TAG_EXIF_VERSION] = b"0232"
    sub[TAG_COLOR_SPACE] = 1  # sRGB
    sub[TAG_PIXEL_X] = int(width)
    sub[TAG_PIXEL_Y] = int(height)
    return exif.tobytes()


def _save_jpeg(im: Image.Image, dst: Path, dpi: int, quality: int, icc: bytes | None) -> None:
    """原子写：先写同目录临时文件，再替换，避免中途失败留下半张图。"""
    tmp = _tmp_path_in(dst.parent, dst.stem, ".jpg")
    kwargs = dict(
        format="JPEG",
        quality=int(quality),
        subsampling=1,
        optimize=True,
        dpi=(int(dpi), int(dpi)),
        exif=build_exif(im.width, im.height, dpi),
    )
    if icc:
        kwargs["icc_profile"] = icc
    try:
        im.save(tmp, **kwargs)
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink()


def write_jpeg(
    im: Image.Image,
    dst: str | os.PathLike,
    dpi: int = 300,
    quality: int = 92,
    icc: bytes | None = None,
) -> dict:
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if icc is None:
        icc = srgb_profile_bytes()
    _save_jpeg(im, dst, dpi, quality, icc)
    return {"path": str(dst), "size": im.size, "dpi": dpi, "quality": quality}


def finalize_sips(path: str | os.PathLike, dpi: int = 300, quality: int = 92) -> bool:
    """macOS 原生转码（与 Finder 同一套 ImageIO 写出流程）。不可用时返回 False。"""
    sips = find_sips()
    path = Path(path)
    if not sips:
        return False
    out = _tmp_path_in(path.parent, path.stem, ".jpg")
    try:
        proc = subprocess.run(
            [
                sips,
                "-s", "format", "jpeg",
                "-s", "formatOptions", str(int(quality)),
                "-s", "dpiWidth", str(int(dpi)),
                "-s", "dpiHeight", str(int(dpi)),
                str(path),
                "--out", str(out),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
            return False
        os.replace(out, path)
        return True
    except Exception:
        return False
    finally:
        if out.exists():
            out.unlink()


def finalize(path: str | os.PathLike, dpi: int = 300, quality: int = 92, native: str = "pillow") -> str:
    """把 JPEG 收尾成标准容器。返回实际使用的方法：'sips' 或 'pillow'。

    native: 'pillow'（默认，全平台一致，会嵌入 ICC）/ 'sips'（仅 macOS，
    与 Finder 同源的 ImageIO 写出流程，但会丢掉嵌入的 ICC，只留 EXIF sRGB 标记）
    """
    path = Path(path)
    if native == "sips":
        if finalize_sips(path, dpi, quality):
            return "sips"
        raise RuntimeError("当前平台没有可用的 sips，请改用 --native pillow")
    icc = read_icc(path) or srgb_profile_bytes()
    im = open_rgb(path)
    _save_jpeg(im, path, dpi, quality, icc)
    return "pillow"


def finalize_sips_available() -> bool:
    return find_sips() is not None


def clean_dir(directory: str | os.PathLike) -> None:
    """清掉 macOS 目录缓存文件；其他平台无副作用。"""
    d = Path(directory)
    if not d.is_dir():
        return
    for junk in d.glob(".DS_Store"):
        try:
            junk.unlink()
        except OSError:
            pass


def verify(
    path: str | os.PathLike,
    expect_size: tuple[int, int] | None = None,
    expect_dpi: int | None = None,
) -> dict:
    """读回文件元数据并完整解码，返回结构化校验结果。"""
    path = Path(path)
    result: dict = {
        "path": str(path),
        "size": None,
        "dpi": None,
        "icc": False,
        "color_space_tag": None,
        "jfif": False,
        "exif": False,
        "problems": [],
    }
    if not path.exists():
        result["problems"].append("文件不存在")
        return result

    head = path.read_bytes()[:4]
    if head[:2] != b"\xff\xd8":
        result["problems"].append("不是 JPEG（缺少 SOI 标记）")

    with path.open("rb") as fh:
        data = fh.read()
    result["jfif"] = b"JFIF\x00" in data[:64]
    result["exif"] = b"Exif\x00\x00" in data[:2048]

    try:
        with Image.open(path) as im:
            result["size"] = im.size
            dpi = im.info.get("dpi")
            result["dpi"] = tuple(round(v) for v in dpi) if dpi else None
            result["icc"] = bool(im.info.get("icc_profile"))
            exif = im.getexif()
            xres, yres = exif.get(TAG_XRES), exif.get(TAG_YRES)
            sub = exif.get_ifd(TAG_EXIF_IFD) if hasattr(exif, "get_ifd") else {}
            result["exif_dpi"] = (float(xres) if xres else None, float(yres) if yres else None)
            result["exif_unit"] = exif.get(TAG_RESUNIT)
            result["colorspace"] = sub.get(TAG_COLOR_SPACE)
            result["exif_pixel"] = (sub.get(TAG_PIXEL_X), sub.get(TAG_PIXEL_Y))
    except Exception as exc:  # noqa: BLE001
        result["problems"].append(f"无法读取元数据：{exc}")
        return result

    try:
        with Image.open(path) as im:
            im.load()  # 完整解码一帧
    except Exception as exc:  # noqa: BLE001
        result["problems"].append(f"无法完整解码：{exc}")

    if expect_size and result["size"] != tuple(expect_size):
        result["problems"].append(f"尺寸不符：期望 {tuple(expect_size)}，实际 {result['size']}")
    if expect_dpi:
        got = result["dpi"][0] if result["dpi"] else None
        if got != int(expect_dpi):
            result["problems"].append(f"像素密度不符：期望 {expect_dpi} DPI，实际 {got}")
        exif_dpi = result["exif_dpi"][0]
        if exif_dpi is None or round(exif_dpi) != int(expect_dpi):
            result["problems"].append(f"EXIF 分辨率缺失或错误：{exif_dpi}")
    if result["colorspace"] not in (1, None):
        result["problems"].append(f"色彩空间不是 sRGB（ColorSpace={result['colorspace']}）")
    # 色彩配置只要有一项成立即可：嵌入 ICC(APP2)，或 EXIF ColorSpace=1(sRGB)
    if not result["icc"] and result["colorspace"] != 1:
        result["problems"].append("缺少色彩配置：既没有嵌入 ICC，也没有 EXIF sRGB 标记")
    if (
        result["size"]
        and result["exif_pixel"]
        and result["exif_pixel"][0]
        and tuple(result["exif_pixel"]) != tuple(result["size"])
    ):
        result["problems"].append(f"EXIF 像素尺寸与真实尺寸不一致：{result['exif_pixel']} vs {result['size']}")

    result["ok"] = not result["problems"]
    return result


def format_report(result: dict) -> str:
    size = result.get("size")
    dpi = result.get("dpi")
    size_txt = f"{size[0]}x{size[1]}" if size else "未知"
    dpi_txt = f"{dpi[0]}x{dpi[1]}" if dpi else "无"
    status = "OK" if result.get("ok") else "FAIL"
    profile = "ICC 嵌入" if result.get("icc") else ("EXIF sRGB" if result.get("colorspace") == 1 else "无")
    lines = [
        f"[{status}] {result['path']}",
        f"  尺寸={size_txt}  DPI={dpi_txt}  色彩={profile}"
        f"  JFIF={'有' if result.get('jfif') else '无'}  EXIF={'有' if result.get('exif') else '无'}",
    ]
    for problem in result.get("problems", []):
        lines.append(f"  ! {problem}")
    return "\n".join(lines)
