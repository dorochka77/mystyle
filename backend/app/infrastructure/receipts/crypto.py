"""Separate-purpose encryption for Moy Nalog session material, derived from SECRET_KEY."""

import json
import os
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_SALT = b"videograph.nalog.v1"
_INFO = b"videograph.nalog.session.v1"


def session_key(secret: str) -> bytes:
    return HKDF(algorithm=SHA256(), length=32, salt=_SALT, info=_INFO).derive(secret.encode())


def seal(key: bytes, payload: dict[str, Any]) -> str:
    nonce = os.urandom(12)
    data = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return (nonce + AESGCM(key).encrypt(nonce, data, None)).hex()


def unseal(key: bytes, blob: str) -> dict[str, Any]:
    try:
        raw = bytes.fromhex(blob)
        if len(raw) < 13:
            raise ValueError("nalog_session_invalid")
        data = AESGCM(key).decrypt(raw[:12], raw[12:], None)
        payload = json.loads(data)
    except (ValueError, InvalidTag, json.JSONDecodeError) as exc:
        raise ValueError("nalog_session_invalid") from exc
    if not isinstance(payload, dict):
        raise ValueError("nalog_session_invalid")
    return payload
