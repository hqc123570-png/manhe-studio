"""Local symmetric encryption for API keys at rest."""
from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet

from .config import SECRET_PATH, ensure_dirs


def _load_key() -> bytes:
    env_key = os.getenv("MANHE_SECRET_KEY", "").strip()
    if env_key:
        return env_key.encode("utf-8")
    ensure_dirs()
    if SECRET_PATH.exists():
        return SECRET_PATH.read_bytes().strip()
    key = Fernet.generate_key()
    SECRET_PATH.write_bytes(key)
    try:
        os.chmod(SECRET_PATH, 0o600)
    except Exception:
        pass
    return key


def _fernet() -> Fernet:
    return Fernet(_load_key())


def encrypt_secret(value: str) -> str:
    value = value or ""
    if not value:
        return ""
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    token = token or ""
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except Exception:
        # A legacy/plain value should not crash the app.
        return ""


def mask_key(value: str) -> str:
    value = value or ""
    if not value:
        return ""
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:3]}{'•' * 8}{value[-4:]}"
