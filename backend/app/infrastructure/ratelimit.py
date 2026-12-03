"""Ограничение частоты запросов по IP: счётчик в Redis на фиксированное окно."""

import logging
import time

from redis import Redis, RedisError

from app.application.config import Environment
from app.application.limits import Limiter, LimitUnavailableError
from app.infrastructure.auth.sessions import _redis
from app.infrastructure.config import get_settings

log = logging.getLogger(__name__)
PREFIX = "vg:rl:"


class RedisLimiter:
    def __init__(self, redis: Redis) -> None:
        self._r = redis

    def hit(self, key: str, window_s: int) -> int:
        window = int(time.time()) // window_s
        k = f"{PREFIX}{key}:{window}"
        pipe = self._r.pipeline()
        pipe.incr(k)
        pipe.expire(k, window_s + 5)
        try:
            count, _ = pipe.execute()
        except RedisError as error:
            raise LimitUnavailableError() from error
        return int(count)


class MemoryLimiter:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def hit(self, key: str, window_s: int) -> int:
        k = f"{key}:{int(time.time()) // window_s}"
        self.counts[k] = self.counts.get(k, 0) + 1
        return self.counts[k]


class NoLimiter:
    def hit(self, key: str, window_s: int) -> int:
        return 0


def get_limiter() -> Limiter:
    # В тестах лимиты включаются явно, чтобы не мешать остальным проверкам.
    if get_settings().environment is Environment.TEST:
        return NoLimiter()
    return RedisLimiter(_redis())
