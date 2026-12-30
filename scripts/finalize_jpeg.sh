#!/usr/bin/env bash
# macOS 旧命令兼容包装：真正的实现已改为跨平台 Python（scripts/finalize_jpeg.py）。
# 用法: bash finalize_jpeg.sh <图片目录> [dpi] [额外参数，如 --native sips]
set -euo pipefail

DIR="${1:?用法: finalize_jpeg.sh <图片目录> [dpi] [--native sips]}"
shift

DPI=300
if [ "$#" -gt 0 ] && [[ "${1}" =~ ^[0-9]+$ ]]; then
  DPI="${1}"
  shift
fi

exec python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/finalize_jpeg.py" "${DIR}" --dpi "${DPI}" "$@"
