"""Сессии входа в Redis. В cookie только случайный токен, в Redis — его хэш."""

import secrets
import uuid
from functools import lru_cache

from redis import Redis

from app.application.auth.sessions import SessionStore
from app.domain.auth.codes import token_hash
from app.infrastructure.config import get_settings

PREFIX = "vg:sess:"


class RedisSessionStore:
    def __init__(self, redis: Redis, prefix: str = PREFIX) -> None:
        self._r = redis
        self._p = prefix

    def create(self, user_id: uuid.UUID, ttl_s: int) -> str:
        token = secrets.token_urlsafe(32)
        self._r.set(self._p + token_hash(token), str(user_id), ex=ttl_s)
        return token

    def get(self, token: str) -> uuid.UUID | None:
        raw = self._r.get(self._p + token_hash(token))
        if raw is None:
            return None
        try:
            return uuid.UUID(raw.decode() if isinstance(raw, bytes) else str(raw))
        except ValueError:
            return None

    def delete(self, token: str) -> None:
        self._r.delete(self._p + token_hash(token))

    def delete_all(self, user_id: uuid.UUID) -> None:
        target = str(user_id).encode()
        cursor = 0
        while True:
            cursor, keys = self._r.scan(cursor=cursor, match=self._p + "*", count=200)
            drop = []
            if keys:
                for key, raw in zip(keys, self._r.mget(keys), strict=True):
                    if raw is None:
                        continue
                    value = raw if isinstance(raw, bytes) else str(raw).encode()
                    if value == target:
                        drop.append(key)
            if drop:
                self._r.delete(*drop)
            if cursor == 0:
                break


class MemorySessionStore:
    def __init__(self) -> None:
        self.items: dict[str, uuid.UUID] = {}

    def create(self, user_id: uuid.UUID, ttl_s: int) -> str:
        token = secrets.token_urlsafe(32)
        self.items[token_hash(token)] = user_id
        return token

    def get(self, token: str) -> uuid.UUID | None:
        return self.items.get(token_hash(token))

    def delete(self, token: str) -> None:
        self.items.pop(token_hash(token), None)

    def delete_all(self, user_id: uuid.UUID) -> None:
        self.items = {key: value for key, value in self.items.items() if value != user_id}


@lru_cache
def _redis() -> Redis:
    return Redis.from_url(str(get_settings().redis_url), socket_timeout=3)


def get_session_store() -> SessionStore:
    return RedisSessionStore(_redis())


def get_admin_session_store() -> SessionStore:
    # Отдельный префикс: токен админки не годится как вход покупателя и наоборот.
    return RedisSessionStore(_redis(), "vg:admin:")
