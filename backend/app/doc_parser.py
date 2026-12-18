"""Parse Word (.docx/.doc) and TXT/Markdown manuscripts."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

from .config import ALLOWED_EXTENSIONS, MAX_TEXT_CHARS, MAX_UPLOAD_BYTES
from .utils import clean_text, clip_text


class DocumentError(ValueError):
    pass


def _decode_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        try:
            return raw.decode("utf-16")
        except Exception:
            pass
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "big5"):
        try:
            text = raw.decode(enc)
            # Reject wrong decodings that produce many replacement / control characters.
            bad = sum(1 for ch in text[:4000] if ch == "\ufffd" or (ord(ch) < 32 and ch not in "\n\r\t"))
            if bad <= max(1, len(text[:4000]) // 500):
                return text
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def _looks_like_garbage(text: str) -> bool:
    sample = text[:5000]
    if not sample:
        return True
    bad = sum(1 for ch in sample if ch == "\ufffd" or (ord(ch) < 32 and ch not in "\n\r\t"))
    return bad / max(1, len(sample)) > 0.08


def _strip_markdown(text: str) -> str:
    text = re.sub(r"```[\s\S]*?```", "\n", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.M)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.M)
    text = re.sub(r"(\*\*|__)(.*?)\1", r"\2", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return text


def _read_docx(raw: bytes) -> tuple[str, str]:
    try:
        from docx import Document  # python-docx
    except Exception as exc:  # pragma: no cover
        raise DocumentError("服务器缺少 python-docx，无法解析 .docx") from exc

    try:
        doc = Document(BytesIO(raw))
    except Exception as exc:
        raise DocumentError("Word 文档解析失败，请确认文件未损坏且为 .docx 格式") from exc

    parts: list[str] = []
    for para in doc.paragraphs:
        line = (para.text or "").strip()
        if line:
            parts.append(line)
    for table in doc.tables:
        for row in table.rows:
            cells = [(c.text or "").strip().replace("\n", " ") for c in row.cells]
            cells = [c for c in cells if c]
            if cells:
                parts.append(" | ".join(cells))
    text = "\n".join(parts)
    doc_title = ""
    try:
        doc_title = (doc.core_properties.title or "").strip()
    except Exception:
        pass
    return text, doc_title


def _read_doc_with_libreoffice(raw: bytes, filename: str) -> str:
    soffice = shutil.which("libreoffice") or shutil.which("soffice")
    if not soffice:
        raise DocumentError("解析旧版 .doc 需要 LibreOffice，请将文件另存为 .docx 后重试，或安装 LibreOffice")
    with tempfile.TemporaryDirectory(prefix="manhe_doc_") as tmp:
        tmp_path = Path(tmp)
        suffix = Path(filename).suffix.lower() or ".doc"
        src = tmp_path / f"input{suffix}"
        src.write_bytes(raw)
        try:
            proc = subprocess.run(
                [soffice, "--headless", "--norestore", "--convert-to", "txt:Text", "--outdir", tmp, str(src)],
                capture_output=True,
                timeout=75,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise DocumentError("旧版 .doc 转换超时，请另存为 .docx 后重试") from exc
        candidates = list(tmp_path.glob("input*.txt"))
        if not candidates:
            err = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()
            raise DocumentError("旧版 .doc 转换失败，请另存为 .docx 后重试" + (f"（{err[:120]}）" if err else ""))
        return _decode_bytes(candidates[0].read_bytes())


def _make_title(filename: str, extracted_title: str, text: str) -> str:
    stem = Path(filename).stem if filename else ""
    stem = re.sub(r"[_\-]+", " ", stem).strip()
    if extracted_title and 1 <= len(extracted_title) <= 48:
        return extracted_title
    if stem and not re.fullmatch(r"(?i)(document|untitled|新建.*文档|文稿\d*)", stem):
        return clip_text(stem, 36)
    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "未命名漫剧")
    return clip_text(re.sub(r"^第[一二三四五六七八九十0-9]+[章回节卷]\s*", "", first_line), 36) or "未命名漫剧"


def parse_document(filename: str, raw: bytes) -> dict:
    filename = (filename or "manuscript.txt").strip().replace("\\", "/").split("/")[-1]
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentError("仅支持 Word（.docx / .doc）和 TXT（.txt / .md）文档")
    if not raw:
        raise DocumentError("文件内容为空")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise DocumentError("文件过大，请上传 20MB 以内的文档")

    extracted_title = ""
    if ext == ".docx":
        text, extracted_title = _read_docx(raw)
    elif ext == ".doc":
        text = _read_doc_with_libreoffice(raw, filename)
    else:
        text = _decode_bytes(raw)
        if ext == ".md":
            text = _strip_markdown(text)
        # A .docx renamed as .txt will contain ZIP magic; give a clearer error.
        if raw[:2] == b"PK" and ext in {".txt", ".md"}:
            raise DocumentError("检测到这是 Word 文档，请将后缀改为 .docx 后上传")

    if _looks_like_garbage(text):
        raise DocumentError("无法识别文档编码，请将 TXT 另存为 UTF-8 编码后重新上传")
    text = clean_text(text)
    if len(text) < 60:
        raise DocumentError("文档内容太短（至少需要 60 个字），才能拆解成漫剧分镜")
    if len(text) > MAX_TEXT_CHARS:
        raise DocumentError(f"文档过长（当前 {len(text):,} 字），请拆分后上传（单次上限 {MAX_TEXT_CHARS:,} 字）")

    title = _make_title(filename, extracted_title, text)
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    return {
        "title": title,
        "source_type": ext.lstrip("."),
        "source_filename": filename,
        "text": text,
        "meta": {
            "chars": len(text),
            "chinese_chars": chinese_chars,
            "paragraphs": len([p for p in re.split(r"\n+", text) if p.strip()]),
        },
    }
