"""Application configuration for 漫核 MANHE Studio."""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("MANHE_DATA_DIR", str(ROOT_DIR / "data"))).resolve()
MEDIA_DIR = DATA_DIR / "media"
PROJECTS_DIR = MEDIA_DIR / "projects"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "manhe.db"
SECRET_PATH = DATA_DIR / ".secret.key"
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

ALLOWED_EXTENSIONS = {".txt", ".docx", ".doc", ".md"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 800_000

# Generation limits. Kept intentionally moderate so a local machine can finish.
MAX_EPISODES = 3
MAX_SHOTS_PER_EPISODE = 9
MIN_SHOTS_PER_EPISODE = 4

STYLES = [
    {"key": "日漫热血", "en": "Shonen anime", "palette": "vivid vermilion, electric cyan, ink black, speed lines", "desc": "强分镜、速度线、燃系光影"},
    {"key": "国风仙侠", "en": "Chinese xianxia ink fantasy", "palette": "jade green, cinnabar red, misty gold, ink wash", "desc": "水墨留白、飘逸衣袂、云海山峦"},
    {"key": "赛博霓虹", "en": "Cyberpunk neon noir", "palette": "neon magenta, cyan, deep violet, rain-slicked streets", "desc": "霓虹雨夜、机械城市、冷暖撞色"},
    {"key": "暗黑悬疑", "en": "Dark mystery thriller", "palette": "charcoal, blood red, cold blue, film grain", "desc": "低照度、高反差、压迫构图"},
    {"key": "治愈清新", "en": "Soft healing anime", "palette": "pastel sky blue, cream, sage green, warm sunlight", "desc": "柔和光线、日常感、清透色彩"},
    {"key": "港漫硬派", "en": "Hong Kong comic action", "palette": "high saturation red, yellow, black, bold ink", "desc": "硬朗线条、强对比色块、张力构图"},
]

ASPECT_RATIOS = {"9:16": (720, 1280), "16:9": (1280, 720)}

def ensure_dirs() -> None:
    for path in (DATA_DIR, MEDIA_DIR, PROJECTS_DIR, UPLOADS_DIR):
        path.mkdir(parents=True, exist_ok=True)

ensure_dirs()
