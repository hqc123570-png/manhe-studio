# 漫核 MANHE Studio

> **上传一篇文档，直接变成一部漫剧。**  
> 支持 Word（`.docx` / `.doc`）与 TXT：自动拆剧本、分集分镜、绘制漫剧画面、合成配音字幕，交付竖屏成片与漫画长图；并内置「全网免费 AI 额度猎手」智能体。

本仓库为**纯文本源码**版本：首页海报、PWA 图标均由应用自身的程序化插画引擎生成，以 SVG 文本随仓库提供，克隆后即可安装运行。大体积界面截图与示例成片不纳入 Git，运行首页「用示例剧本试玩」可一键重新生成示例漫剧《纸月亮与霓虹鲸》。

## 功能特性

- **文档直传**：`.docx`（python-docx）、`.txt`（UTF-8/GBK 自动识别）；旧版 `.doc` 由 LibreOffice 转文本（未安装时给出清晰提示）。
- **零 Key 本地预演引擎**：不配置任何 API Key 也能完整出片。规则拆解剧本 → 角色/分镜/旁白/对白 → 程序化漫画画面 → 配音（edge-tts，可无声降级）→ ASS 烧录字幕 → ffmpeg 渲染 MP4；同时生成整集漫画长图与 SRT 字幕。
- **8 种画风、双画幅**：国风仙侠 / 日漫热血 / 都市霓虹 / 暗黑幻想 / 治愈清新 / 港漫硬派 / 赛博朋克 / 古风唯美；9:16 竖屏或 16:9 横屏，支持多集。
- **真实模型可选接入**：文本、图像、配音、视频四类 OpenAI 兼容服务商模板；API Key 使用本机 `data/.secret.key` 加密保存，不上传云端。
- **匿名使用的额度猎手**：扫描 16 个公开官方来源（实时抓取 + 内置快照兜底 + 去重），整理全网公开免费 AI 额度（文本 / 生图 / 配音 / 视频），给出领取步骤、分类筛选、收藏与状态跟踪。只收录公开可领取的免费额度，**不绕过验证码、风控或付费墙，不批量注册账号，不抓取非公开接口**。
- **响应式 PWA**：手机 / 平板 / 电脑自适应，可添加到主屏幕；数据默认存本机 SQLite，媒体文件存本地磁盘。

## 快速开始

环境要求：

- Python **3.10+**
- Node.js **18+**（仅首次构建前端需要）
- `ffmpeg` 与 `ffprobe`（成片渲染必需）
- 中文字体 `Noto Sans CJK` / `Noto Serif CJK`（成片标题与字幕）
- 可选 `LibreOffice`（仅解析旧版 `.doc` 时需要）

Ubuntu / Debian 安装系统依赖：

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nodejs npm \
  ffmpeg fonts-noto-cjk fonts-noto-cjk-extra libreoffice-writer libcairo2
```

macOS：`brew install ffmpeg && brew install --cask font-noto-sans-cjk font-noto-serif-cjk libreoffice`，Node 与 Python 用官网安装包即可。

### 一键启动（推荐）

```bash
git clone https://github.com/hqc123570-png/manhe-studio.git
cd manhe-studio
chmod +x start.sh
./start.sh
```

脚本会自动创建 `.venv`、安装后端依赖、安装并构建前端，然后启动服务。看到 `Uvicorn running` 后打开 **<http://127.0.0.1:8000>**；同一 Wi‑Fi 下的手机可用脚本打印的局域网地址访问。

```bash
./start.sh --port 8010        # 换端口
./start.sh --rebuild          # 强制重建前端
./start.sh --reinstall        # 重装依赖
./start.sh --help             # 查看全部参数
```

### Docker 方式

```bash
docker compose up --build -d
# 访问 http://127.0.0.1:8000 ；数据持久化在 manhe_data 卷
docker compose logs -f        # 查看日志
docker compose down           # 停止
```

> 注：构建机未安装 Docker，Dockerfile / compose 仅做过静态检查，未在本机实际构建验证；若使用中遇到问题请优先用 `./start.sh`。

### 手动方式（开发模式）

```bash
# 终端 1：后端
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload

# 终端 2：前端热更新
cd frontend && npm install && npm run dev   # http://127.0.0.1:5173，已代理 /api 与 /media
```

## 使用说明（小白版）

1. 打开首页「创作台」，拖入 `.docx` / `.doc` / `.txt` 小说、剧本或故事梗概，也可以直接粘贴文本。
2. 选择画风与画幅，点击「开始生成」；没有 Key 也能跑，默认使用本地预演引擎。
3. 页面自动进入工作室：可查看任务进度、分集列表、每个分镜的画面/旁白/对白，手动编辑角色、分镜、笔记，或重新生成单个分镜。
4. 完成后即可在线预览成片、下载 MP4 / SRT / 漫画长图；多集内容分别在每集卡片里下载。
5. 想快速体验？点击首页「用示例剧本试玩」，系统会为《纸月亮与霓虹鲸》生成 2 集 18 镜示例成片。

## 接入真实模型（可选）

进入左侧「模型与密钥」→「添加服务商」，选择内置模板并填写 Base URL、模型名、API Key，可设为文本 / 图像 / 配音 / 视频用途的默认服务。

- 任何 OpenAI 兼容的对话或生图接口均可接入；失败时自动回退到本地预演画面，不会让整集任务失败。
- 旧版 `.doc` 请先安装 LibreOffice；`.docx` 与 `.txt` 不依赖 Office。
- 若个别分镜配音合成失败，该分镜会置为无声并继续渲染，日志会提示「部分配音合成失败，将用无声分镜继续」。

## 项目结构

```text
manhe-studio/
├── README.md / LICENSE / start.sh / Dockerfile / docker-compose.yml
├── .env.example / .gitignore / .dockerignore / .gitattributes
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py           # FastAPI 路由与静态托管
│       ├── config.py         # 路径、限制、画风与画幅
│       ├── db.py             # SQLite 建表与连接
│       ├── doc_parser.py     # Word / TXT 解析
│       ├── local_engine.py   # 零 Key 规则拆剧本引擎
│       ├── local_art.py      # 程序化 SVG→PNG 漫画分镜引擎
│       ├── ai_engine.py      # OpenAI 兼容文本拆解
│       ├── media_engine.py   # 配音、字幕、ffmpeg 成片、漫画长图
│       ├── pipeline.py       # 后台生成流水线
│       ├── providers.py      # 自定义服务商与密钥加密
│       ├── quota_hunter.py   # 免费额度猎手（抓取/去重/分类）
│       ├── jobs.py / utils.py / security.py / sample_story.py
└── frontend/
    ├── index.html / package.json / vite.config.ts / tsconfig.json
    ├── public/               # icon.svg、hero-*.svg、manifest、Service Worker
    └── src/                  # React 18 + TypeScript：创作台/作品库/工作室/额度猎手/服务商
```

## 额度猎手说明

- 官方来源优先：内置 16 个公开入口，本次实测 16 个来源中 4 个实时抓取命中、12 个使用内置快照，整理出 26 条去重线索（15 条来自官方来源，14 条实时可用）。
- 结果随时间与地区变化，额度数量与可用性以各服务商官网为准；请遵守各平台条款，不要用于违规批量注册或滥用。
- 支持手动刷新全量扫描、查看领取步骤、标记领取状态与收藏。

## 已验证与已知边界

- **已实测**：Playwright 无头浏览器在桌面 1440×1000 与手机 390×844 下遍历全部 5 个页面，无脚本报错、手机端无横向溢出；实测 `.docx` 上传→自动建项目→出图配音渲染全流程；取消任务、编辑分镜、角色弹窗、漫画长图、收藏、全量扫描等交互通过；`./start.sh` 从零创建虚拟环境并启动成功。
- **未实测**：Docker 构建（构建机无 Docker）；第三方真实模型 API 调用（需要用户自己的 Key，接口按 OpenAI 兼容格式实现并带失败回退）。
- **默认引擎性质**：不开 Key 时是**规则化剧本拆解 + 程序化漫画风画面 + 配音合成**的本地预演引擎，适合零成本出完整成片与本地创作验证，不是扩散模型生成的照片级插画。
- 额度猎手只抓取公开页面，受网络与站点改版影响；离线或抓取失败时自动使用内置快照。

## 数据与隐私

- 所有文档、分镜图、音频、成片与 SQLite 数据库均保存在本机 `data/`（或 `MANHE_DATA_DIR`），不会主动上传服务器。
- 服务商 API Key 使用 Fernet 对称加密后入库，主密钥为本机 `data/.secret.key` 或环境变量 `MANHE_SECRET_KEY`；不要把 `data/` 或 `.env` 提交到仓库。
- 上传大小、文档文本长度与任务并发均有服务端校验；请勿将服务直接暴露在公网而不加访问控制。

## License

MIT © manhe-studio contributors
