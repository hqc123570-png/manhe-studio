# syntax=docker/dockerfile:1

# ---------- 阶段 1：构建前端 ----------
FROM node:22-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ /build/frontend/
RUN npm run build

# ---------- 阶段 2：运行后端并托管前端 ----------
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MANHE_DATA_DIR=/app/data

# ffmpeg：成片渲染；fonts-noto-cjk + extra：中文字体与标题字重；
# libreoffice-writer：旧版 .doc 解析；libcairo2：SVG 漫画分镜转 PNG。
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg \
      fonts-noto-cjk \
      fonts-noto-cjk-extra \
      libreoffice-writer \
      libcairo2 \
      ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/app ./app
COPY --from=frontend /build/frontend/dist /app/frontend/dist

RUN mkdir -p /app/data /app/data/media/projects /app/data/uploads \
    && useradd --create-home --uid 10001 manhe \
    && chown -R manhe:manhe /app

USER manhe
VOLUME ["/app/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).read()" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
