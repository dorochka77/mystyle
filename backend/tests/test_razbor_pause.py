"""Ручная пауза разбора: отдельный статус, который планировщик не трогает."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.domain.razbor.entities import PAUSED
from app.infrastructure.persistence.models import OrderReport
from app.infrastructure.razbor import pause
from app.infrastructure.razbor.repository import SqlRepository


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://")
    OrderReport.__table__.create(engine)  # type: ignore[attr-defined]
    return Session(engine)


def _report(session: Session, status: str, attempts: int = 2) -> uuid.UUID:
    oid = uuid.uuid4()
    session.add(
        OrderReport(
            id=uuid.uuid4(),
            order_id=oid,
            status=status,
            step="draw",
            images_done=0,
            images_total=8,
            cost_kopecks=0,
            attempts=attempts,
        )
    )
    session.commit()
    return oid


def test_paused_report_is_not_dispatched_and_resume_returns_it(session: Session) -> None:
    oid = _report(session, "queued")
    assert pause.pause(session, oid)
    assert SqlRepository(session).queued_report_ids() == []
    row = session.scalar(select(OrderReport).where(OrderReport.order_id == oid))
    assert row is not None
    assert row.status == PAUSED

    assert pause.resume(session, oid)
    session.refresh(row)
    assert row.status == "queued"
    assert row.attempts == 0
    assert SqlRepository(session).queued_report_ids() == [row.id]


def test_finished_report_cannot_be_paused(session: Session) -> None:
    oid = _report(session, "succeeded")
    assert not pause.pause(session, oid)
    assert not pause.resume(session, oid)
