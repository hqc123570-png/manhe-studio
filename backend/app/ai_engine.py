"""LLM-powered script adaptation with strict JSON normalisation."""
from __future__ import annotations

import json

from .config import MAX_EPISODES, MAX_SHOTS_PER_EPISODE, STYLES
from .local_engine import CAMERA_MOTIONS, PALETTE_COLORS, SHOT_SIZES, _detect_sfx, _scene_prompt
from .providers import ProviderError, provider_chat
from .utils import clip_text, extract_json_block

SYSTEM_PROMPT = """你是「漫核 MANHE Studio」的 AI 漫剧总导演，擅长把小说/文档改编成节奏紧凑、画面感极强的竖屏或横屏漫剧。

你必须只输出一个 JSON 对象（不要 Markdown、不要解释），结构如下：
{
  "characters": [
    {"name":"角色名","role":"主角/关键搭档/对手/配角","description":"一句话人物小传","appearance":"稳定可复用的外貌与服装设定（发型、服装、配色、标志物）","voice":"female|male|elder","color":"#RRGGBB"}
  ],
  "episodes": [
    {
      "title": "第1集 标题",
      "synopsis": "40字以内本集梗概",
      "shots": [
        {
          "scene": "这一镜具体画面内容（人物、动作、环境、情绪，60字以内）",
          "shot_size": "远景|全景|中景|近景|特写",
          "camera_motion": "缓推|横移|跟随|慢拉|环绕感|快推|定格",
          "narration": "旁白（45字以内，可留空）",
          "dialogue": "对白原文（45字以内，没有对白则留空）",
          "speaker": "说话角色名（无对白则留空）",
          "sfx": "环境音效（如 钟声回荡/雨声淅沥）",
          "image_prompt": "可直接交给文生图模型的详细画面提示词：人物+动作+场景+构图+光影+画风+色彩，强调无文字无水印",
          "negative_prompt": "低质量，模糊，多余手指，文字，水印",
          "duration": 4.0
        }
      ]
    }
  ],
  "notes": "改编说明，可为空"
}

创作规则：
1. 最多 3 集，每集 6-9 个分镜；每个分镜只讲一个清晰动作或情绪，结尾留钩子。
2. 忠实于原文的人物关系与核心情节，可以压缩但不要编造无关主线；保留最有张力的对白。
3. 角色造型必须具体、可复用，同一角色在不同镜头保持同一发型、服装和配色。
4. image_prompt 要像真正的分镜绘画指令：写清景别、人物站位、动作、环境、光源、色彩与画风；不要要求图片中出现文字、字幕或对话气泡。
5. 旁白与对白互补，不要重复；对白必须有明确 speaker。
6. 只返回合法 JSON，所有字符串使用双引号，不要有注释或尾随逗号。"""


def _map_voice(raw: str, idx: int) -> str:
    value = (raw or "").lower()
    if any(k in value for k in ("female", "女", "xiaoxiao", "xiaoyi", "少女")):
        return "zh-CN-XiaoxiaoNeural"
    if any(k in value for k in ("elder", "老", "长者", "爷爷", "yunjian", "沉稳")):
        return "zh-CN-YunjianNeural"
    if any(k in value for k in ("male", "男", "少年", "yunxi", "清朗")):
        return "zh-CN-YunxiNeural"
    return "zh-CN-XiaoxiaoNeural" if idx % 2 == 0 else "zh-CN-YunxiNeural"


def _valid_hex(color: str) -> bool:
    c = (color or "").strip()
    return len(c) == 7 and c.startswith("#") and all(ch in "0123456789abcdefABCDEF" for ch in c[1:])


def analyze_with_llm(provider: dict, *, title: str, text: str, style_key: str, max_chars: int = 5600) -> dict:
    style = next((s for s in STYLES if s["key"] == style_key), STYLES[0])
    truncated = len(text) > max_chars
    manuscript = text[:max_chars]
    if truncated:
        # Cut at a sentence boundary when possible so the model doesn't end mid-sentence.
        pos = max(manuscript.rfind("。"), manuscript.rfind("！"), manuscript.rfind("？"))
        if pos > max_chars * 0.6:
            manuscript = manuscript[: pos + 1]
    user_prompt = f"""请把下面的原文改编成 AI 漫剧分镜脚本。

作品名：{title}
画风：{style['key']}（{style['en']}）
画风色彩关键词：{style['palette']}
输出集数：1-{MAX_EPISODES} 集，每集 6-{MAX_SHOTS_PER_EPISODE} 镜。

【原文开始】
{manuscript}
【原文结束】

只输出 JSON 对象。"""
    raw = provider_chat(
        provider,
        [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_prompt}],
        temperature=0.72,
        max_tokens=5200,
        timeout=120.0,
    )
    try:
        data = extract_json_block(raw)
    except Exception as exc:
        raise ProviderError("模型返回内容不是合法 JSON，已回退本地引擎") from exc
    if not isinstance(data, dict):
        raise ProviderError("模型返回结构不符合预期，已回退本地引擎")

    # --- characters ---
    characters: list[dict] = []
    seen_names: set[str] = set()
    for idx, item in enumerate(data.get("characters") or []):
        if not isinstance(item, dict):
            continue
        name = clip_text(str(item.get("name") or "").strip(), 12)
        if not name or name in seen_names:
            continue
        seen_names.add(name)
        color = str(item.get("color") or "").strip()
        if not _valid_hex(color):
            color = PALETTE_COLORS[idx % len(PALETTE_COLORS)]
        characters.append(
            {
                "idx": len(characters),
                "name": name,
                "role": clip_text(str(item.get("role") or ("主角" if not characters else "配角")), 10),
                "description": clip_text(str(item.get("description") or ""), 120),
                "appearance": clip_text(str(item.get("appearance") or "造型简洁，具有高辨识度"), 160),
                "voice": _map_voice(str(item.get("voice") or ""), len(characters)),
                "color": color,
            }
        )
    names = [c["name"] for c in characters]

    # --- episodes & shots ---
    episodes: list[dict] = []
    raw_episodes = data.get("episodes") or data.get("scenes") or []
    if not isinstance(raw_episodes, list):
        raise ProviderError("模型返回的分集结构不符合预期，已回退本地引擎")
    for ep_idx, ep_raw in enumerate(raw_episodes[:MAX_EPISODES]):
        if not isinstance(ep_raw, dict):
            continue
        raw_shots = ep_raw.get("shots") or ep_raw.get("storyboards") or []
        if not isinstance(raw_shots, list) or not raw_shots:
            continue
        shots: list[dict] = []
        for s_idx, s_raw in enumerate(raw_shots[:MAX_SHOTS_PER_EPISODE]):
            if not isinstance(s_raw, dict):
                continue
            scene = clip_text(str(s_raw.get("scene") or s_raw.get("visual") or ""), 160)
            narration = clip_text(str(s_raw.get("narration") or ""), 120)
            dialogue = clip_text(str(s_raw.get("dialogue") or ""), 95)
            speaker = clip_text(str(s_raw.get("speaker") or ""), 12)
            if not scene and not narration and not dialogue:
                continue
            if not scene:
                scene = narration or dialogue
            shot_size = str(s_raw.get("shot_size") or "").strip()
            if shot_size not in SHOT_SIZES:
                shot_size = SHOT_SIZES[s_idx % len(SHOT_SIZES)]
            camera = str(s_raw.get("camera_motion") or "").strip()
            if camera not in CAMERA_MOTIONS:
                camera = CAMERA_MOTIONS[s_idx % len(CAMERA_MOTIONS)]
            image_prompt = clip_text(str(s_raw.get("image_prompt") or ""), 520)
            if not image_prompt:
                image_prompt = _scene_prompt(scene, characters, style_key, shot_size, s_idx)
            elif "无文字" not in image_prompt and "no text" not in image_prompt.lower():
                image_prompt += "，无文字，无水印，高细节"
            if speaker and names and speaker not in names:
                speaker = ""
            if dialogue and not speaker:
                speaker = names[0] if names else "画外音"
            neg = clip_text(str(s_raw.get("negative_prompt") or "文字，水印，模糊，低质量，多余手指，肢体变形"), 160)
            try:
                duration = float(s_raw.get("duration") or 4.0)
            except Exception:
                duration = 4.0
            duration = max(3.0, min(8.0, duration))
            shots.append(
                {
                    "idx": len(shots),
                    "scene": scene,
                    "shot_size": shot_size,
                    "camera_motion": camera,
                    "narration": narration,
                    "dialogue": dialogue,
                    "speaker": speaker if dialogue else "",
                    "sfx": clip_text(str(s_raw.get("sfx") or _detect_sfx(scene)), 30),
                    "image_prompt": image_prompt,
                    "negative_prompt": neg,
                    "duration": round(duration, 2),
                }
            )
        if not shots:
            continue
        episodes.append(
            {
                "idx": len(episodes),
                "title": clip_text(str(ep_raw.get("title") or f"第{len(episodes) + 1}集"), 40),
                "synopsis": clip_text(str(ep_raw.get("synopsis") or ""), 100),
                "shots": shots,
            }
        )
    if not episodes:
        raise ProviderError("模型没有返回有效分镜，已回退本地引擎")

    notes = str(data.get("notes") or "").strip()
    if truncated:
        notes = (notes + " " if notes else "") + f"原文较长，本次由模型优先改编前 {len(manuscript)} 字，原文已完整保留。"
    return {
        "engine": "llm",
        "characters": characters,
        "episodes": episodes,
        "notes": notes[:300],
        "raw_usage": len(raw),
    }
