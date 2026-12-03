"""Подключение к PostgreSQL."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.infrastructure.config import get_settings


class Base(DeclarativeBase):
    pass


def connection_args(url: str) -> dict[str, int]:
    """Не держим HTTP/миграции минутами при недоступной PostgreSQL."""
    return {"connect_timeout": 5} if url.startswith("postgresql") else {}


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    url = str(settings.database_url)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        connect_args=connection_args(url),
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)
