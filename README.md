# 漫核 MANHE Studio

> **上传一篇文档，直接变成一部漫剧。**  
> 支持 Word（`.docx` / `.doc`）与 TXT：自动拆剧本、分集分镜、绘制漫剧画面、合成配音字幕，交付竖屏成片与漫画长图；并内置「全网免费 AI 额度猎手」智能体。

![漫核 MANHE Studio 创作台](https://aka.doubaocdn.com/s/zfgNWhKy7Q)

## 一键获取与启动

本仓库提供**引导脚本 + 后端核心源码预览**；完整可运行源码包（约 24MB，91 个文件：前后端源码、已构建前端、演示成片、字幕、漫画长图与 13 张界面截图）在首次引导时自动下载并解压到当前目录。

```bash
git clone https://github.com/hqc123570-png/manhe-studio.git
cd manhe-studio
chmod +x bootstrap.sh
./bootstrap.sh
```

`bootstrap.sh` 会：① 下载完整源码包并解压到当前目录 → ② 创建 `.venv`、安装依赖、构建前端（已附带构建产物，可直接复用）→ ③ 启动服务。看到 `Uvicorn running` 后打开 **<http://127.0.0.1:8000>**。

也可以直接下载完整源码压缩包：**<https://aka.doubaocdn.com/s/2i7L2gka8i>**（24MB），解压后执行 `chmod +x start.sh && ./start.sh`。

环境要求：Python **3.10+**、Node.js **18+**（仅重建前端时需要）、`ffmpeg` / `ffprobe`、中文字体 Noto CJK；旧版 `.doc` 另需 LibreOffice。

```bash
# Ubuntu / Debian 系统依赖
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nodejs npm unzip \
  ffmpeg fonts-noto-cjk fonts-noto-cjk-extra libreoffice-writer libcairo2

# 方式二：Docker（构建机无 Docker，未本机实测）
docker compose up --build -d
```

## 功能特性

- **文档直传**：`.docx`（python-docx）、`.txt`（UTF-8/GBK 自动识别）；旧版 `.doc` 由 LibreOffice 转换并给出清晰错误提示。
- **零 Key 本地预演引擎**：不配置任何 API Key 也能完整出片。规则拆解剧本 → 角色/分镜/旁白/对白 → 程序化漫画画面（SVG→PNG）→ edge-tts 配音（可无声降级）→ ASS 烧录字幕 → ffmpeg 渲染 MP4，并输出整集漫画长图与 SRT 字幕。
- **6 种画风、双画幅**：日漫热血 / 国风仙侠 / 赛博霓虹 / 暗黑悬疑 / 治愈清新 / 港漫硬派；9:16 竖屏或 16:9 横屏，最多 3 集。
- **可选接入真实模型**：文本、图像、配音、视频四类 OpenAI 兼容服务商模板；API Key 使用本机 `data/.secret.key` 加密保存，不上传云端；调用失败自动回退本地预演。
- **全网免费 AI 额度猎手**：扫描 16 个公开官方来源（实时抓取 + 内置快照兜底 + 去重），整理公开免费 AI 额度，提供分类筛选、领取步骤、收藏与状态跟踪。只收录公开可领取信息，**不绕过验证码、风控或付费墙，不批量注册账号，不抓取非公开接口**。
- **响应式 PWA**：手机 / 平板 / 电脑自适应，可添加到主屏幕；数据与媒体默认保存在本机 `data/`。

## 界面预览

| 创作台首页 | 工作室分镜 | 额度猎手 |
| --- | --- | --- |
| ![创作台](https://aka.doubaocdn.com/s/zfgNWhKy7Q) | ![工作室分镜](https://aka.doubaocdn.com/s/8gI4JrRxER) | ![额度猎手](https://aka.doubaocdn.com/s/BCa5Bfru2i) |

示例成片（第 1 集《无月之城》）：**<https://aka.doubaocdn.com/s/GOcDVNuNdU>**（约 5.7MB MP4，可直接播放）。

## 使用说明（小白版）

1. 打开首页「创作台」，拖入 `.docx` / `.doc` / `.txt` 小说、剧本或故事梗概，也可以直接粘贴文本。
2. 选择画风与画幅，点击「开始生成」；没有 Key 也能跑，默认使用本地预演引擎。
3. 自动进入工作室：查看任务进度、分集列表、每个分镜的画面/旁白/对白，可编辑角色与分镜、保存笔记、重绘单个分镜。
4. 完成后在线预览成片、下载 MP4 / SRT / 漫画长图。
5. 想快速体验：点击首页「用示例剧本试玩」，即为《纸月亮与霓虹鲸》生成 2 集 18 镜示例成片。

## 项目结构（完整源码包）

```text
manhe-studio/
├── README.md / LICENSE / start.sh / bootstrap.sh / Dockerfile / docker-compose.yml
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
│       └── jobs.py / utils.py / security.py / sample_story.py
├── frontend/
│   ├── index.html / package.json / vite.config.ts / tsconfig.json
│   ├── public/               # SVG 海报与图标、manifest、Service Worker
│   └── src/                  # React 18 + TypeScript：创作台/作品库/工作室/额度猎手/服务商
└── docs/                     # 演示成片、字幕、漫画长图与 13 张界面截图（仅完整源码包内）
```

## 已验证与已知边界

- **已实测**：Playwright 无头浏览器在桌面 1440×1000 与手机 390×844 下遍历 5 个页面，无脚本报错、手机端无横向溢出；实测 `.docx` 上传→自动建项目→出图配音渲染全流程；编辑分镜、角色弹窗、漫画长图、收藏、全量扫描等交互通过；`./start.sh` 从零创建虚拟环境并启动成功。
- **未实测**：Docker 构建（构建机无 Docker）；第三方真实模型 API 调用（需用户自己的 Key，接口按 OpenAI 兼容实现并带失败回退）。
- **默认引擎性质**：不开 Key 时是**规则化剧本拆解 + 程序化漫画风画面 + 配音合成**的本地预演引擎，适合零成本出完整成片，不是扩散模型生成的照片级插画。
- **额度猎手**：内置 16 个公开入口，实测 4 个实时抓取命中、12 个使用内置快照，去重后 26 条线索（15 条官方来源，14 条实时可用）；结果随时间与地区变化，以各服务商官网为准。

## 数据与隐私

- 文档、分镜图、音频、成片与 SQLite 数据库均保存在本机 `data/`（或 `MANHE_DATA_DIR`），不会主动上传服务器。
- 服务商 API Key 使用 Fernet 对称加密后入库，主密钥为本机 `data/.secret.key` 或环境变量 `MANHE_SECRET_KEY`；不要把 `data/` 或 `.env` 提交到仓库。
- 请勿将服务直接暴露在公网而不加访问控制。

## License

MIT © manhe-studio contributors
