"""Нормализация email и хэши: email и код в базе только как HMAC с секретом сервера."""

import hashlib
import hmac
import re
import secrets

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s.]{2,63}$")


def normalize_email(raw: str) -> str | None:
    email = raw.strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        return None
    return email


def _hmac(kind: str, value: str, *, secret: bytes) -> str:
    key = secret
    return hmac.new(key, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def email_hash(email: str, *, secret: bytes) -> str:
    return _hmac("email", email, secret=secret)


def code_hash(challenge_id: str, code: str, *, secret: bytes) -> str:
    # Код привязан к конкретному запросу: тот же код из другого письма не подойдёт.
    return _hmac("code", f"{challenge_id}:{code}", secret=secret)


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
