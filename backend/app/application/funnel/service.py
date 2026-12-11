"""Воронка посещений: уникальный посетитель по случайной cookie, без фото и почты."""

import hashlib
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import TypeGuard

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.reporting.queries import period_start
from app.infrastructure.persistence.models import (
    FunnelEvent,
    Order,
    OrderReport,
    OrderVideo,
    PaymentAttempt,
    Refund,
    TemplateRun,
    User,
)

VISITOR_COOKIE = "vg_vid"
VISITOR_COOKIE_MAX_AGE = 365 * 24 * 3600

SITE = "site"
UPLOAD_PAGE = "upload_page"
PHOTO_UPLOADED = "photo_uploaded"
PUBLIC_STEPS = frozenset({SITE, UPLOAD_PAGE})
ALL_STEPS = frozenset({SITE, UPLOAD_PAGE, PHOTO_UPLOADED})

MOSCOW = timezone(timedelta(hours=3))
_BOT = re.compile(r"bot|crawler|spider|slurp|facebookexternalhit|preview", re.I)


@dataclass(frozen=True)
class FunnelStats:
    site: int
    upload_page: int
    uploaded: int
    not_uploaded: int
    registered: int
    paid_users: int
    revenue_kopecks: int
    tax_kopecks: int
    robokassa_fee_kopecks: int
    routerai_cost_kopecks: int
    net_kopecks: int


def valid_visitor(token: str | None) -> TypeGuard[str]:
    return token is not None and 20 <= len(token) <= 100


def visitor_token(current: str | None) -> str:
    return current if valid_visitor(current) else secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def is_bot(user_agent: str | None) -> bool:
    return bool(user_agent and _BOT.search(user_agent))


def moscow_day(now: datetime) -> str:
    return now.astimezone(MOSCOW).date().isoformat()


def record(session: Session, visitor_hash: str, step: str, now: datetime | None = None) -> None:
    if step not in ALL_STEPS:
        raise ValueError(step)
    now = now or datetime.now(UTC)
    dialect = session.get_bind().dialect.name
    insert = sqlite_insert if dialect == "sqlite" else pg_insert
    session.execute(
        insert(FunnelEvent)
        .values(
            id=uuid.uuid4(),
            visitor_hash=visitor_hash,
            step=step,
            day=moscow_day(now),
            created_at=now,
        )
        .on_conflict_do_nothing(index_elements=["visitor_hash", "step", "day"])
    )
    session.commit()


def _distinct(session: Session, step: str, start: datetime | None) -> int:
    query = select(func.count(func.distinct(FunnelEvent.visitor_hash))).where(
        FunnelEvent.step == step
    )
    if start is not None:
        query = query.where(FunnelEvent.created_at >= start)
    return session.scalar(query) or 0


def stats(
    session: Session,
    period: str,
    now: datetime | None = None,
    profit_since: datetime | None = None,
) -> FunnelStats:
    start = period_start(period, now or datetime.now(UTC))
    money_start = later(start, profit_since)
    uploaded_any = select(FunnelEvent.visitor_hash).where(FunnelEvent.step == PHOTO_UPLOADED)
    missing = select(func.count(func.distinct(FunnelEvent.visitor_hash))).where(
        FunnelEvent.step == UPLOAD_PAGE,
        FunnelEvent.visitor_hash.not_in(uploaded_any),
    )
    if start is not None:
        missing = missing.where(FunnelEvent.created_at >= start)
    registered_q = select(func.count()).select_from(User)
    paid_ids = (
        select(Order.user_id)
        .join(PaymentAttempt, PaymentAttempt.order_id == Order.id)
        .where(
            PaymentAttempt.status == "succeeded",
            Order.source != "admin",
            Order.user_id.is_not(None),
        )
    )
    paid_users_q = select(func.count()).select_from(User).where(User.id.in_(paid_ids))
    revenue_q = select(func.coalesce(func.sum(PaymentAttempt.amount_kopecks), 0)).where(
        PaymentAttempt.status == "succeeded"
    )
    refund_q = select(func.coalesce(func.sum(Refund.amount_kopecks), 0)).where(
        Refund.status == "succeeded"
    )
    report_cost_q = select(func.coalesce(func.sum(OrderReport.cost_kopecks), 0))
    video_cost_q = select(func.coalesce(func.sum(OrderVideo.cost_kopecks), 0))
    template_cost_q = select(func.coalesce(func.sum(TemplateRun.cost_kopecks), 0))
    if start is not None:
        registered_q = registered_q.where(User.created_at >= start)
        paid_users_q = paid_users_q.where(User.created_at >= start)
    if money_start is not None:
        revenue_q = revenue_q.where(PaymentAttempt.created_at >= money_start)
        refund_q = refund_q.where(Refund.created_at >= money_start)
        report_cost_q = report_cost_q.where(OrderReport.created_at >= money_start)
        video_cost_q = video_cost_q.where(OrderVideo.created_at >= money_start)
        template_cost_q = template_cost_q.where(TemplateRun.created_at >= money_start)
    received = int(session.scalar(revenue_q) or 0) - int(session.scalar(refund_q) or 0)
    if received < 0:
        received = 0
    tax = _percent(received, 400)
    fee = _percent(received, 340)
    routerai = (
        int(session.scalar(report_cost_q) or 0)
        + int(session.scalar(video_cost_q) or 0)
        + int(session.scalar(template_cost_q) or 0)
    )
    return FunnelStats(
        site=_distinct(session, SITE, start),
        upload_page=_distinct(session, UPLOAD_PAGE, start),
        uploaded=_distinct(session, PHOTO_UPLOADED, start),
        not_uploaded=session.scalar(missing) or 0,
        registered=session.scalar(registered_q) or 0,
        paid_users=session.scalar(paid_users_q) or 0,
        revenue_kopecks=received,
        tax_kopecks=tax,
        robokassa_fee_kopecks=fee,
        routerai_cost_kopecks=routerai,
        net_kopecks=received - tax - fee - routerai,
    )


def later(a: datetime | None, b: datetime | None) -> datetime | None:
    """Более поздняя из двух границ; None значит «без границы»."""
    if a is None:
        return b
    if b is None:
        return a
    return max(a, b)


def _percent(amount: int, basis_points: int) -> int:
    """Округление до копейки: basis_points 400 = 4%, 340 = 3,4%."""
    return (amount * basis_points + 5000) // 10000
