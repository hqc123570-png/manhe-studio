#!/usr/bin/env bash
# 漫核 MANHE Studio · GitHub 引导启动脚本
# 首次运行会下载完整源码包（约 24MB，含前端源码/构建产物、示例成片与截图）并解压到当前目录，然后启动应用。
set -Eeuo pipefail

cd "$(dirname "$0")"
ROOT="$(pwd)"
PKG_URL="${MANHE_PACKAGE_URL:-https://aka.doubaocdn.com/s/2i7L2gka8i}"
ZIP="${TMPDIR:-/tmp}/manhe-studio-v1.0-source.zip"

if [ ! -f "$ROOT/backend/app/pipeline.py" ] || [ ! -d "$ROOT/frontend/src" ]; then
  echo "[漫核] 正在下载完整源码包（约 24MB）..."
  if command -v curl >/dev/null 2>&1; then
    curl -fL --retry 2 -A "Mozilla/5.0" "$PKG_URL" -o "$ZIP"
  elif command -v wget >/dev/null 2>&1; then
    wget -O "$ZIP" "$PKG_URL"
  else
    echo "[错误] 需要 curl 或 wget 来下载源码包" >&2
    exit 1
  fi
  if command -v unzip >/dev/null 2>&1; then
    unzip -q -o "$ZIP" -d "$ROOT"
  else
    echo "[错误] 需要 unzip，请先安装：sudo apt install -y unzip" >&2
    exit 1
  fi
  chmod +x "$ROOT/start.sh" "$ROOT/bootstrap.sh" 2>/dev/null || true
  echo "[漫核] 完整源码已解压到：$ROOT"
fi

exec bash "$ROOT/start.sh" "$@"
