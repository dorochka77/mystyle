"""Планировщик подхватывает только фото, которые висят в обработке дольше двух минут."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.domain.photos.status import CHECKED, PROCESSING
from app.infrastructure.persistence.models import Photo
from app.infrastructure.persistence.session import Base


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s


def _photo(session: Session, status: str, age: timedelta) -> uuid.UUID:
    photo_id = uuid.uuid4()
    now = datetime.now(UTC)
    session.add(
        Photo(
            id=photo_id,
            draft_token_hash="draft",
            status=status,
            created_at=now - age,
            expires_at=now + timedelta(hours=1),
        )
    )
    session.commit()
    return photo_id


def test_enqueue_skips_fresh_processing_and_takes_stuck(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.infrastructure import celery_app

    fresh = _photo(session, PROCESSING, timedelta(seconds=20))
    stuck = _photo(session, PROCESSING, timedelta(minutes=3))
    done = _photo(session, CHECKED, timedelta(minutes=10))

    class _Maker:
        def __call__(self) -> Session:
            return session

    monkeypatch.setattr(
        "app.infrastructure.persistence.session.get_sessionmaker",
        lambda: _Maker(),
    )
    sent: list[str] = []
    monkeypatch.setattr(
        celery_app.process_photo_upload,
        "delay",
        lambda photo_id: sent.append(photo_id),
    )

    assert celery_app.enqueue_photo_uploads() == 1
    assert sent == [str(stuck)]
    assert str(fresh) not in sent
    assert str(done) not in sent
