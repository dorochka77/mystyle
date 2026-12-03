"""Scoped database resource, independent of HTTP."""

from collections.abc import Iterator

from sqlalchemy.orm import Session

from app.infrastructure.persistence.session import get_sessionmaker


def get_session() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session
