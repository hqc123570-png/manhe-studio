"""Offline script adaptation engine.

Turns an arbitrary manuscript into episodes, characters and comic-drama shots without
external API calls. An LLM provider (when configured) can replace this step, but the
local engine is deterministic and keeps the product usable with zero keys.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

from .config import MAX_EPISODES, MAX_SHOTS_PER_EPISODE, MIN_SHOTS_PER_EPISODE, STYLES
from .utils import clip_text

HEADING_RE = re.compile(
    r"^(第[零一二三四五六七八九十百千万两\d]+[章回节集卷部].{0,24}|楔子.{0,20}|序章.{0,20}|引子.{0,20}|尾声.{0,20}|番外.{0,20}|Episode\s*\d+.{0,20})$"
)

STOP_NAMES = set(
    """他们 她们 我们 你们 自己 这里 那里 这个 那个 这时 此时 那时 一个 一声 一下 只是 然后 于是
忽然 突然 仿佛 似乎 什么 怎么 为什么 没有 不是 可以 已经 还是 就是 因为 所以 如果 虽然 但是 而且
声音 目光 脸上 心里 手中 身后 眼前 世界 夜色 空气 地方 东西 人们 男人 女人 少年 少女 老人 孩子
对方 众人 有人 没人 那人 这人 不知 只见 接着 终于 果然 竟然 居然 两人 二人 大家 所有人 整座 城市
月光 天空 海面 天台 钟楼 楼梯 铁盒 纸月 月亮 鲸鱼 霓虹 电线 耳机 画笔 时候 画师 守钟人 小姑娘 爷爷
女孩 男孩 老太 老头 中年 青年 姑娘 小姐 先生 师傅 老板 医生 老师 同学 父亲 母亲 妈妈 爸爸 哥哥
姐姐 弟弟 妹妹 随后 这时 那时 只是 可是 于是 接着 果然 突然 忽然 竟然 居然 自然 当然 依然 仍然
一边 一面 一下 一切 一点 一阵 一片 一团 一道 一双 一只 一棵 一座 一条 一场 这里 那里 哪里
""".split()
)

NAME_STOP_CHARS = set("的了着在是不也又便就都还只把被让给和与但而却才我你他她它们这那哪谁吗呢吧啊呀哦嗯哈")
ACTION_LOOKAHEAD = (
    "说|道|问|答|喊|笑|叫|低声|轻声|沉声|冷声|抬头|回头|皱眉|点头|摇头|接过|望着|看向|望向|低头|站起|站在|坐|蹲|"
    "走|跑|转身|推|拉|伸|把|从|摘下|摸出|举起|攥紧|愣住|点头|摇头|抬头|开口|回答|追问|叹气|笑了一声"
)
SPEECH_RE = re.compile(r"[“「\"]([^”」\"]{1,120})[”」\"]")
ACTION_NAMES_RE = re.compile(rf"[\u4e00-\u9fa5]{{2,4}}(?={ACTION_LOOKAHEAD})")
SPEECH_NAMES_RE = re.compile(r"([\u4e00-\u9fa5]{2,3})(?:说|道|问|答|喊道|笑道|低声说|轻声说|沉声说)")

PALETTE_COLORS = ["#FF4D24", "#0E9F8A", "#F2B134", "#5B6CFF", "#E255A1", "#8B5CF6"]
ADVERB_SUFFIXES = ["猛地", "猛然", "缓缓", "慢慢", "轻轻", "静静", "默默", "悄悄", "重重", "紧紧", "微微", "淡淡", "冷冷", "突然", "忽然", "连忙", "急忙", "赶紧", "立刻", "立即", "不禁", "忍不住"]
BAD_NAME_ENDINGS = set("地得着了过起下上来的去住")
BAD_NAME_WORDS = set("猛地 猛然 缓缓 慢慢 轻轻 静静 默默 悄悄 重重 紧紧 微微 淡淡 冷冷 突然 忽然 连忙 急忙 赶紧 立刻 立即 正在 已经 一直 仍然 还是 只是 不过 随后 接着 最后 终于 果然 竟然 居然 自然 当然 依然".split())
SPEECH_VERBS = "说|道|问|答|喊|笑|开口|回答|追问|喊道|笑道|低声说|轻声说|沉声说"
ACTION_WORDS = set(
    "抬头 低头 回头 转身 抬头 皱眉 点头 摇头 接过 望着 看向 望向 站起 站在 蹲 走 跑 推 拉 伸 摘下 摸出 举起 攥紧 愣住 开口 回答 追问 叹气 笑 喊 叫 问 答 说".split()
)
SHOT_SIZES = ["远景", "全景", "中景", "近景", "特写", "中景", "全景", "近景", "特写"]
CAMERA_MOTIONS = ["缓推", "横移", "跟随", "慢拉", "固定", "环绕感", "快推", "缓推", "定格"]
SHOT_SIZE_EN = {
    "远景": "extreme wide establishing shot",
    "全景": "wide full shot",
    "中景": "medium shot",
    "近景": "close-up shot",
    "特写": "dramatic extreme close-up",
}


def _style_meta(style_key: str) -> dict:
    for item in STYLES:
        if item["key"] == style_key:
            return item
    return STYLES[0]


def _is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 34:
        return False
    if re.search(r"[。！？!?；;，,]$", s):
        return False
    return bool(HEADING_RE.match(s))


def _clean_heading(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip()).strip(" #*-—_")


def _split_sentences(text: str) -> list[str]:
    """Split into sentences while keeping closing quotes with the sentence."""
    parts = re.split(r"(?<=[。！？!?…])[\s\n]*", text.replace("\n", " "))
    out: list[str] = []
    for part in parts:
        p = part.strip()
        if not p:
            continue
        # If closing quote starts the next fragment, attach it to the previous sentence.
        if p[0] in "”」\"’" and out:
            out[-1] += p[0]
            p = p[1:].strip()
        if p:
            out.append(p)
    if not out and text.strip():
        out = [text.strip()]
    return out


def _cap_text(text: str, limit: int) -> tuple[str, bool]:
    text = text.strip()
    if len(text) <= limit:
        return text, False
    cut = text[:limit]
    pos = max(cut.rfind("。"), cut.rfind("！"), cut.rfind("？"), cut.rfind("”"), cut.rfind("」"))
    if pos > limit * 0.55:
        cut = cut[: pos + 1]
    return cut.strip(), True


def _split_into_episodes(text: str, max_episodes: int = MAX_EPISODES) -> tuple[list[dict], str]:
    lines = text.splitlines()
    heading_indices = [(i, _clean_heading(line)) for i, line in enumerate(lines) if _is_heading(line)]
    notes: list[str] = []
    raw_sections: list[tuple[str, str]] = []

    if heading_indices:
        first_idx = heading_indices[0][0]
        preamble = "\n".join(lines[:first_idx]).strip()
        for pos, (line_idx, heading) in enumerate(heading_indices):
            end = heading_indices[pos + 1][0] if pos + 1 < len(heading_indices) else len(lines)
            body = "\n".join(lines[line_idx + 1 : end]).strip()
            if body and len(body) >= 30:
                raw_sections.append((heading, body))
        if preamble and len(preamble) >= 80:
            if raw_sections:
                raw_sections[0] = (raw_sections[0][0], preamble + "\n\n" + raw_sections[0][1])
            else:
                raw_sections.append(("序章", preamble))
        elif preamble and raw_sections and not raw_sections[0][0].lower().startswith(("序", "楔", "引")):
            raw_sections[0] = (raw_sections[0][0], preamble + "\n\n" + raw_sections[0][1])
    else:
        # No explicit chapters: split evenly by sentence count into 1-3 episodes.
        sentences = _split_sentences(text)
        total_chars = sum(len(s) for s in sentences)
        ep_count = 1 if total_chars < 650 else (2 if total_chars < 1800 else max_episodes)
        ep_count = min(ep_count, max_episodes, max(1, len(sentences)))
        if ep_count == 1:
            raw_sections.append(("", text))
        else:
            size = len(sentences) / ep_count
            for i in range(ep_count):
                chunk = sentences[int(i * size) : int((i + 1) * size)]
                if chunk:
                    raw_sections.append(("", "".join(chunk)))

    if len(raw_sections) > max_episodes:
        notes.append(f"原文共识别出 {len(raw_sections)} 节，本次先改编前 {max_episodes} 节，原文已完整保留。")
        raw_sections = raw_sections[:max_episodes]

    episodes: list[dict] = []
    for idx, (heading, body) in enumerate(raw_sections):
        capped, was_capped = _cap_text(body, 1500)
        if was_capped:
            notes.append(f"第 {idx + 1} 集原文较长，本地引擎优先改编前 {len(capped)} 字。")
        title = heading or f"第{idx + 1}集 " + clip_text(re.sub(r"\s+", "", _split_sentences(capped)[0] if capped else "未命名"), 12)
        synopsis = clip_text(re.sub(r"\s+", "", capped), 78)
        episodes.append({"idx": idx, "title": title, "synopsis": synopsis, "content": capped})

    if not episodes:
        episodes = [{"idx": 0, "title": "第1集", "synopsis": clip_text(text, 78), "content": clip_text(text, 1500)}]
    return episodes, " ".join(dict.fromkeys(notes))


def extract_characters(text: str) -> list[dict]:
    """Heuristic Chinese character extraction, good enough for zero-config adaptation."""
    counts: Counter[str] = Counter()

    def normalize_fragment(frag: str) -> str:
        for adv in ADVERB_SUFFIXES:
            if frag.endswith(adv) and len(frag) > len(adv) + 1:
                frag = frag[: -len(adv)]
                break
        cand = frag[-2:]
        if cand in STOP_NAMES or cand in BAD_NAME_WORDS or cand in ACTION_WORDS or any(c in NAME_STOP_CHARS for c in cand) or cand[-1] in BAD_NAME_ENDINGS:
            if len(frag) == 3 and frag not in STOP_NAMES and frag not in BAD_NAME_WORDS and frag not in ACTION_WORDS and not any(c in NAME_STOP_CHARS for c in frag) and frag[-1] not in BAD_NAME_ENDINGS:
                cand = frag
            else:
                return ""
        return cand

    for m in ACTION_NAMES_RE.finditer(text):
        cand = normalize_fragment(m.group(0))
        if cand:
            counts[cand] += 2
    for m in SPEECH_NAMES_RE.finditer(text):
        cand = normalize_fragment(m.group(1))
        if cand:
            counts[cand] += 3

    candidates: list[tuple[str, int]] = []
    for name, action_score in counts.items():
        total = text.count(name)
        if total < 2 or action_score < 2:
            continue
        candidates.append((name, total * 2 + action_score))
    candidates.sort(key=lambda x: x[1], reverse=True)
    names = [n for n, _ in candidates[:4]]

    if not names:
        # Fall back to a single protagonist if the text uses first-person narration.
        if "我" in text[:400] or "我" in text:
            names = ["主角"]
        else:
            return []

    characters: list[dict] = []
    for idx, name in enumerate(names):
        first = text.find(name)
        window = text[max(0, first - 45) : first + len(name) + 60] if first >= 0 else text[:200]
        female_score = sum(window.count(w) for w in ["她", "少女", "姑娘", "女孩", "长发", "裙", "发梢", "眼眶", "女孩", "母亲", "姐姐", "妹妹"])
        male_score = sum(window.count(w) for w in ["他", "少年", "男孩", "胡须", "工装", "先生", "父亲", "哥哥", "弟弟"])
        elder = any(w in window for w in ["爷爷", "老人", "老头", "白发", "银发", "花白", "眼镜"])
        if female_score > male_score:
            gender = "female"
        elif male_score > female_score:
            gender = "male"
        else:
            gender = "female" if idx % 2 == 0 else "male"

        if gender == "female":
            voice = "zh-CN-XiaoxiaoNeural"
            voice_label = "清亮少女音"
            looks = ["利落的深色短发，眼神明亮而倔强，身穿轻便的撞色外套，袖口留着颜料的痕迹", "高马尾，眉眼干净，穿一件宽松连帽卫衣，行动间带着风", "长发随手束起，沉静的目光里藏着锐气，衣着简洁利落"][idx % 3]
        elif elder or (gender == "male" and idx >= 2 and any(w in window for w in ["老", "旧", "守"])):
            voice = "zh-CN-YunjianNeural"
            voice_label = "沉稳长者音"
            looks = "银灰短发，戴一副圆框眼镜，身着旧式呢料外套，神情温和而笃定"
        else:
            voice = "zh-CN-YunxiNeural"
            voice_label = "清朗少年音"
            looks = ["微乱黑发，轮廓清瘦，穿深色工装夹克，身上带着机油与海风的味道", "短发利落，身形挺拔，深色披风被风掀起一角，眼神警觉", "眉眼锋利，黑色高领外套衬得脸色冷白，习惯把手插在口袋里"][idx % 3]

        if idx == 0:
            role = "主角"
        elif idx == 1:
            role = "关键搭档"
        else:
            role = "重要配角"

        description = f"在故事中出场 {text.count(name)} 次，是推动剧情的关键人物。可由 AI 或手动进一步补充人物小传。"
        characters.append(
            {
                "idx": idx,
                "name": name,
                "role": role,
                "description": description,
                "appearance": looks,
                "voice": voice,
                "voice_label": voice_label,
                "color": PALETTE_COLORS[idx % len(PALETTE_COLORS)],
            }
        )
    return characters


def _find_speaker(beat: str, quote_span: tuple[int, int], names: list[str], characters: list[dict] | None = None, quote_text: str = "") -> str:
    start, end = quote_span
    before = beat[max(0, start - 30) : start]
    after = beat[end : end + 28]

    # 1) Speaker mentioned right before the quote (nearest name wins).
    best = ""
    best_pos = 999
    for name in names:
        p = before.rfind(name)
        if p >= 0 and (len(before) - p) < best_pos:
            best, best_pos = name, len(before) - p
    if best:
        return best

    # 2) Speaker attribution right after the quote: must be name + speech verb.
    attr_after = re.search(rf"([\u4e00-\u9fa5]{{2,4}})(?:{SPEECH_VERBS})", after)
    if attr_after:
        frag = attr_after.group(1)
        for name in names:
            if name in frag:
                return name

    # 2b) A name acting immediately after the quote, unless it is clearly a reaction/action.
    head_after = after[:14]
    for m in re.finditer(r"[\u4e00-\u9fa5]{2,4}", head_after):
        for name in names:
            if m.group(0).startswith(name):
                tail = head_after[m.start() + len(name) : m.start() + len(name) + 4]
                if not re.match(r"(回头|抬头|低头|转身|看见|望向|看着|愣住|站|坐|蹲|把|从|推开|拿|接)", tail):
                    return name

    # 3) "老人/老者/爷爷" before quote maps to an elder-looking character.
    if re.search(r"(老人|老者|爷爷|老先生)", before[-16:]) and characters:
        for c in characters:
            if c["name"].startswith("老") or "银" in c.get("appearance", "") or "爷爷" in c.get("description", "") or (c.get("voice") == "zh-CN-YunjianNeural"):
                return c["name"]

    # 4) If the quote directly addresses one of two characters, the other one is speaking.
    if len(names) == 2:
        mentioned = [n for n in names if n in quote_text]
        if len(mentioned) == 1:
            return names[1] if mentioned[0] == names[0] else names[0]

    # 5) Default to the protagonist (first detected character).
    return names[0] if names else ""


def _extract_dialogue(beat: str, names: list[str], characters: list[dict] | None = None) -> tuple[str, str]:
    matches = list(SPEECH_RE.finditer(beat))
    if not matches:
        return "", ""
    # Prefer the longest quote in the beat (usually the line that matters).
    match = max(matches, key=lambda m: len(m.group(1)))
    dialogue = clip_text(match.group(1).strip(), 90)
    speaker = _find_speaker(beat, match.span(1), names, characters, match.group(1))
    if not speaker:
        speaker = names[0] if names else "画外音"
    return dialogue, speaker


def _strip_quotes_for_narration(beat: str) -> str:
    text = beat
    # Remove speaker attributions around quotes and the quoted lines themselves.
    text = re.sub(r"([\u4e00-\u9fa5]{2,4})(?:说|道|问|答|喊|笑|低声说|轻声说|沉声说)[，,:：]?\s*[“「\"][^”」\"]*[”」\"]", r"\1开口。", text)
    text = SPEECH_RE.sub("", text)
    text = re.sub(r"[，,。；;、\s]{2,}", "，", text).strip("，, ")
    if text and text[-1] not in "。！？!?…":
        text += "。"
    return text


def _detect_sfx(text: str) -> str:
    rules = [
        (("钟声", "大钟", "敲响", "钟楼"), "钟声回荡"),
        (("海浪", "海面", "浪", "码头", "港"), "海浪与远风"),
        (("雨", "雨点", "雨夜"), "雨声淅沥"),
        (("耳机", "电流", "信号", "电台"), "电流沙沙声"),
        (("脚步", "台阶", "楼梯"), "脚步声回响"),
        (("风", "海风", "呼啸"), "风声掠过"),
        (("笑", "笑声", "呼喊"), "人群喧闹"),
        (("机械", "轰鸣", "射灯", "轰鸣"), "机械低鸣"),
    ]
    for keys, sfx in rules:
        if any(k in text for k in keys):
            return sfx
    return "环境底噪轻响"


def _scene_prompt(scene: str, characters: list[dict], style_key: str, shot_size: str, idx: int) -> str:
    st = _style_meta(style_key)
    present = [c for c in characters if c["name"] in scene]
    if not present and characters:
        present = [characters[idx % min(len(characters), 2)]]
    names = "、".join(c["name"] for c in present) if present else "主角"
    looks = "；".join(f"{c['name']}：{c['appearance']}" for c in present[:2]) if present else "原创主角，造型统一"
    clean_scene = clip_text(re.sub(r"\s+", " ", scene).strip(), 120)
    return (
        f"{clean_scene}。人物：{names}。造型设定：{looks}。"
        f"画面风格：{st['key']}（{st['en']}），{SHOT_SIZE_EN.get(shot_size, 'cinematic shot')}，"
        f"色彩：{st['palette']}，电影级构图，强烈明暗对比，细腻漫画线稿，高细节，无文字，无水印。"
    )


def _partition_sentences(sentences: list[str], target_groups: int) -> list[list[str]]:
    if not sentences:
        return []
    target_groups = max(1, min(target_groups, len(sentences)))
    total = sum(len(s) for s in sentences)
    target_len = total / target_groups
    groups: list[list[str]] = []
    current: list[str] = []
    current_len = 0
    for i, sent in enumerate(sentences):
        remaining_sents = len(sentences) - i
        remaining_groups = target_groups - len(groups)
        if current and (current_len >= target_len or remaining_sents == remaining_groups - 1) and len(groups) < target_groups - 1:
            groups.append(current)
            current, current_len = [], 0
        current.append(sent)
        current_len += len(sent)
    if current:
        groups.append(current)
    # Merge tiny tail groups into previous if it would create an extra group.
    if len(groups) > target_groups:
        tail = groups.pop()
        groups[-1].extend(tail)
    return groups


def analyze_locally(title: str, text: str, style_key: str) -> dict:
    style = style_key if any(s["key"] == style_key for s in STYLES) else STYLES[0]["key"]
    characters = extract_characters(text)
    names = [c["name"] for c in characters]
    episodes_meta, notes = _split_into_episodes(text)
    episodes: list[dict] = []

    for ep_meta in episodes_meta:
        content = ep_meta["content"]
        sentences = _split_sentences(content)
        total_chars = sum(len(s) for s in sentences)
        target_shots = max(MIN_SHOTS_PER_EPISODE, min(MAX_SHOTS_PER_EPISODE, round(total_chars / 95)))
        target_shots = min(target_shots, max(1, len(sentences)))
        groups = _partition_sentences(sentences, target_shots)
        shots: list[dict] = []
        for idx, group in enumerate(groups):
            beat = "".join(group).strip()
            if not beat:
                continue
            dialogue, speaker = _extract_dialogue(beat, names, characters)
            narration_raw = _strip_quotes_for_narration(beat) if dialogue else beat
            narration = clip_text(re.sub(r"\s+", "", narration_raw), 118)
            if not narration:
                narration = clip_text(re.sub(r"\s+", "", beat), 110)
            scene = clip_text(re.sub(r"\s+", "", beat), 130)
            shot_size = SHOT_SIZES[idx % len(SHOT_SIZES)]
            camera = CAMERA_MOTIONS[idx % len(CAMERA_MOTIONS)]
            shots.append(
                {
                    "idx": idx,
                    "scene": scene,
                    "shot_size": shot_size,
                    "camera_motion": camera,
                    "narration": narration,
                    "dialogue": dialogue,
                    "speaker": speaker if dialogue else "",
                    "sfx": _detect_sfx(beat),
                    "image_prompt": _scene_prompt(scene, characters, style, shot_size, idx),
                    "negative_prompt": "文字，水印，签名，模糊，低质量，多余手指，肢体变形，画面裁切",
                    "duration": 3.8,
                }
            )
        episodes.append(
            {
                "idx": ep_meta["idx"],
                "title": ep_meta["title"],
                "synopsis": ep_meta["synopsis"],
                "shots": shots,
            }
        )
    return {"engine": "local", "characters": characters, "episodes": episodes, "notes": notes}


def stable_seed(*parts: object) -> int:
    raw = "|".join(str(p) for p in parts).encode("utf-8")
    return int(hashlib.sha1(raw).hexdigest()[:8], 16)
