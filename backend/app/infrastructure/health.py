"""Technical readiness probes; no HTTP dependency."""

import redis
from sqlalchemy import text

from app.infrastructure.config import get_settings
from app.infrastructure.persistence.session import get_engine


def check_database() -> bool:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return False
    return True


def check_redis() -> bool:
    try:
        with redis.Redis.from_url(str(get_settings().redis_url), socket_timeout=2) as client:
            return bool(client.ping())
    except Exception:
        return False
