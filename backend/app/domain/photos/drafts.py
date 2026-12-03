"""Черновик без аккаунта: браузер хранит случайный токен, база — только его хеш."""

import hashlib
import secrets
import uuid

DRAFT_COOKIE = "vg_draft"
DRAFT_COOKIE_MAX_AGE = 7 * 24 * 3600


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def valid_token(token: str | None) -> bool:
    return token is not None and 20 <= len(token) <= 100


def draft_token(current: str | None) -> str:
    """Тот же черновик, если токен годный, иначе новый."""
    return current if current is not None and valid_token(current) else secrets.token_urlsafe(32)


def owns(
    obj_draft_hash: str, obj_user: uuid.UUID | None, draft: str | None, user: uuid.UUID | None
) -> bool:
    """A bound account owns its media; an old anonymous cookie cannot bypass that account."""
    if obj_user is not None:
        return user == obj_user
    return valid_token(draft) and secrets.compare_digest(obj_draft_hash, token_hash(draft or ""))
