"""Общий лимит внешних задач. Источник занятых слотов — сохранённые задачи в PostgreSQL.

Redis доставляет задания, но его перезапуск не освобождает реальные задачи RouterAI.
Строка провайдера блокируется только на время проверки и сохранения нового состояния,
никогда на время сетевого вызова. Неизвестная отправка продолжает занимать слот.
"""

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.infrastructure.persistence.models import OrderVideo, ProviderGate, TemplateRun


def available(session: Session, provider: str, limit: int) -> bool:
    if limit < 1:
        return True  # 0 — без ограничений
    dialect = session.get_bind().dialect.name
    insert = sqlite_insert if dialect == "sqlite" else pg_insert
    session.execute(insert(ProviderGate).values(provider=provider).on_conflict_do_nothing())
    session.execute(
        select(ProviderGate).where(ProviderGate.provider == provider).with_for_update()
    ).scalar_one()
    customer = (
        session.scalar(
            select(func.count())
            .select_from(OrderVideo)
            .where(
                OrderVideo.provider == provider,
                OrderVideo.status.in_(("submitting", "running", "submission_unknown")),
            )
        )
        or 0
    )
    admin = (
        session.scalar(
            select(func.count())
            .select_from(TemplateRun)
            .where(
                TemplateRun.provider == provider,
                TemplateRun.status.in_(("submitting", "running", "needs_review")),
            )
        )
        or 0
    )
    return customer + admin < limit
