#!/usr/bin/env bash
# 漫核 MANHE Studio · 一键启动脚本（Linux / macOS / WSL）
set -Eeuo pipefail

cd "$(dirname "$0")"
ROOT="$(pwd)"

# 读取同目录 .env（如果存在）
if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$ROOT/.env"
  set +a
fi

HOST="${MANHE_HOST:-0.0.0.0}"
PORT="${MANHE_PORT:-8000}"
PYTHON_BIN="${PYTHON:-python3}"
REBUILD=0
REINSTALL=0

usage() {
  cat <<'EOF'
漫核 MANHE Studio · 一键启动

用法：
  ./start.sh                 首次自动安装依赖、构建前端并启动服务
  ./start.sh --rebuild       强制重新构建前端
  ./start.sh --reinstall     强制重新安装 Python 与前端依赖
  ./start.sh --port 8010     指定端口（默认 8000）
  ./start.sh --host 127.0.0.1 只允许本机访问（默认 0.0.0.0）
  ./start.sh --help          显示本帮助

环境变量（也可写入 .env）：
  MANHE_PORT / MANHE_HOST / MANHE_DATA_DIR / MANHE_SECRET_KEY / PYTHON
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --rebuild) REBUILD=1; shift ;;
    --reinstall) REINSTALL=1; REBUILD=1; shift ;;
    --port) PORT="${2:?--port 需要一个端口号}"; shift 2 ;;
    --port=*) PORT="${1#*=}"; shift ;;
    --host) HOST="${2:?--host 需要一个地址}"; shift 2 ;;
    --host=*) HOST="${1#*=}"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数：$1（使用 --help 查看用法）" >&2; exit 2 ;;
  esac
done

say()  { printf '\033[1;36m[漫核]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[提示]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[错误]\033[0m %s\n' "$*" >&2; exit 1; }

# ---------- 1. 基础环境检查 ----------
command -v "$PYTHON_BIN" >/dev/null 2>&1 || fail "未找到 python3。Ubuntu/Debian 请先执行：sudo apt install -y python3 python3-venv python3-pip"
"$PYTHON_BIN" - <<'PY' || fail "需要 Python 3.10 或更高版本。"
import sys
raise SystemExit(0 if sys.version_info >= (3, 10) else 1)
PY

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  fail "未找到 ffmpeg / ffprobe（成片渲染必需）。
  Ubuntu/Debian 执行：sudo apt install -y ffmpeg fonts-noto-cjk fonts-noto-cjk-extra libreoffice-writer
  macOS 执行：brew install ffmpeg"
fi

if ! command -v libreoffice >/dev/null 2>&1 && ! command -v soffice >/dev/null 2>&1; then
  warn "未找到 LibreOffice：.docx / .txt 不受影响，但旧版 .doc 文件将无法解析。
  Ubuntu/Debian 可执行：sudo apt install -y libreoffice-writer"
fi

# ---------- 2. Python 虚拟环境与依赖 ----------
if [ ! -x "$ROOT/.venv/bin/python" ]; then
  say "首次运行：正在创建 Python 虚拟环境 .venv ..."
  if ! "$PYTHON_BIN" -m venv "$ROOT/.venv"; then
    fail "创建虚拟环境失败。Ubuntu/Debian 请先安装：sudo apt install -y python3-venv"
  fi
fi
PY="$ROOT/.venv/bin/python"

if [ "$REINSTALL" = "1" ] || [ ! -f "$ROOT/.venv/.manhe-deps" ]; then
  say "正在安装后端依赖（首次约需 1–2 分钟）..."
  "$PY" -m pip install --upgrade pip >/dev/null
  "$PY" -m pip install -r "$ROOT/backend/requirements.txt"
  date -u +"%Y-%m-%dT%H:%M:%SZ" > "$ROOT/.venv/.manhe-deps"
fi

# ---------- 3. 前端构建 ----------
if [ "$REBUILD" = "1" ] || [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  command -v npm >/dev/null 2>&1 || fail "未找到 npm（构建前端需要 Node.js 18+）。
  请安装 Node.js：https://nodejs.org/zh-cn （或使用 Docker 运行，无需安装 Node）"
  say "正在构建前端界面..."
  (
    cd "$ROOT/frontend"
    if [ "$REINSTALL" = "1" ] || [ ! -d node_modules ]; then
      npm install --no-audit --no-fund
    fi
    npm run build
  )
fi

# ---------- 4. 启动服务 ----------
say "环境就绪，正在启动 漫核 MANHE Studio ..."
echo "  本机访问：http://127.0.0.1:${PORT}"
if [ "$HOST" = "0.0.0.0" ]; then
  LAN_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
  [ -n "${LAN_IP:-}" ] && echo "  局域网访问：http://${LAN_IP}:${PORT}（手机连同一 Wi-Fi 可添加到主屏幕）"
fi
echo "  数据目录：${MANHE_DATA_DIR:-$ROOT/data}"
echo "  按 Ctrl+C 停止服务"
echo

exec "$PY" -m uvicorn app.main:app --app-dir "$ROOT/backend" --host "$HOST" --port "$PORT"
