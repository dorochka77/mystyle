"""Воронка посещений: уникальный посетитель по случайной cookie, без фото и почты."""

import hashlib
import re
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from typing import TypeGuard

from sqlalchemy import and_, func, literal_column, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.reporting.queries import period_start
from app.infrastructure.persistence.models import (
    FreePreview,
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
PHOTO_REJECTED = "photo_rejected"
PAY_STEP_OPENED = "pay_step_opened"
PAY_BUTTON_CLICKED = "pay_button_clicked"
ORDER_CREATED = "order_created"
PAYMENT_URL_ISSUED = "payment_url_issued"
PDF_DOWNLOADED = "pdf_downloaded"
FREE_PREVIEW_STARTED = "free_preview_started"
FREE_PREVIEW_READY = "free_preview_ready"
FREE_PREVIEW_IMAGE_VIEWED = "free_preview_image_viewed"
FREE_PREVIEW_LIMITED = "free_preview_limited"
FREE_PREVIEW_TO_PAY = "free_preview_to_pay"
CHECKOUT_VALIDATION_ERROR = "checkout_validation_error"

CHECKOUT_VALIDATION_REASONS = frozenset(
    {
        "email_invalid",
        "privacy_missing",
        "pd_consent_missing",
        "promo_invalid",
    }
)

PUBLIC_STEPS = frozenset(
    {
        SITE,
        UPLOAD_PAGE,
        PAY_STEP_OPENED,
        PAY_BUTTON_CLICKED,
        FREE_PREVIEW_IMAGE_VIEWED,
        FREE_PREVIEW_TO_PAY,
        CHECKOUT_VALIDATION_ERROR,
    }
)
ALL_STEPS = frozenset(
    {
        SITE,
        UPLOAD_PAGE,
        PHOTO_UPLOADED,
        PHOTO_REJECTED,
        PAY_STEP_OPENED,
        PAY_BUTTON_CLICKED,
        ORDER_CREATED,
        PAYMENT_URL_ISSUED,
        PDF_DOWNLOADED,
        FREE_PREVIEW_STARTED,
        FREE_PREVIEW_READY,
        FREE_PREVIEW_IMAGE_VIEWED,
        FREE_PREVIEW_LIMITED,
        FREE_PREVIEW_TO_PAY,
        CHECKOUT_VALIDATION_ERROR,
    }
)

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
    preview_routerai_cost_kopecks: int = 0
    paid_routerai_cost_kopecks: int = 0
    photo_rejected: int = 0
    photo_reject_reasons: dict[str, int] = field(default_factory=dict)
    paid_users_period: int = 0
    paid_orders_period: int = 0
    unpaid_orders_period: int = 0
    pay_step_opened: int = 0
    pay_button_clicked: int = 0
    order_created: int = 0
    payment_url_issued: int = 0
    pdf_downloaded: int = 0
    free_preview_started: int = 0
    free_preview_ready: int = 0
    free_preview_image_viewed: int = 0
    free_preview_limited: int = 0
    free_preview_to_pay: int = 0
    checkout_validation_errors: int = 0
    checkout_validation_error_reasons: dict[str, int] = field(default_factory=dict)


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


def _clean_reason(reason: str | None, *, step: str | None = None) -> str | None:
    if not reason:
        return None
    cleaned = reason.strip()[:64]
    if not cleaned:
        return None
    if step == CHECKOUT_VALIDATION_ERROR:
        low = cleaned.lower()
        return low if low in CHECKOUT_VALIDATION_REASONS else None
    return cleaned


def record(
    session: Session,
    visitor_hash: str,
    step: str,
    now: datetime | None = None,
    *,
    reason: str | None = None,
) -> None:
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
            reason=_clean_reason(reason, step=step),
            created_at=now,
        )
        .on_conflict_do_nothing(index_elements=["visitor_hash", "step", "day"])
    )
    session.commit()


def record_from_cookie(
    session: Session,
    visitor_cookie: str | None,
    step: str,
    *,
    reason: str | None = None,
) -> None:
    """Безопасная запись серверного шага воронки по vg_vid (ошибка не ломает запрос)."""
    if not valid_visitor(visitor_cookie):
        return
    try:
        record(session, token_hash(visitor_cookie), step, reason=reason)
    except Exception:
        session.rollback()


def _distinct(session: Session, step: str, start: datetime | None) -> int:
    query = select(func.count(func.distinct(FunnelEvent.visitor_hash))).where(
        FunnelEvent.step == step
    )
    if start is not None:
        query = query.where(FunnelEvent.created_at >= start)
    return session.scalar(query) or 0


def _reasons(
    session: Session,
    step: str,
    start: datetime | None,
    *,
    allowed: frozenset[str] | None = None,
) -> dict[str, int]:
    reason_expr = func.coalesce(FunnelEvent.reason, literal_column("'unknown'"))
    query = (
        select(
            reason_expr,
            func.count(func.distinct(FunnelEvent.visitor_hash)),
        )
        .where(FunnelEvent.step == step)
        .group_by(reason_expr)
    )
    if start is not None:
        query = query.where(FunnelEvent.created_at >= start)
    raw = {str(reason): int(cnt) for reason, cnt in session.execute(query).all()}
    if allowed is not None:
        return {k: v for k, v in raw.items() if k in allowed}
    return raw


def stats(
    session: Session,
    period: str,
    now: datetime | None = None,
    profit_since: datetime | None = None,
) -> FunnelStats:
    start = period_start(period, now or datetime.now(UTC))
    money_start = later(start, profit_since)
    uploaded_in_period = select(FunnelEvent.visitor_hash).where(FunnelEvent.step == PHOTO_UPLOADED)
    if start is not None:
        uploaded_in_period = uploaded_in_period.where(FunnelEvent.created_at >= start)
    missing = select(func.count(func.distinct(FunnelEvent.visitor_hash))).where(
        FunnelEvent.step == UPLOAD_PAGE,
        FunnelEvent.visitor_hash.not_in(uploaded_in_period),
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
    # Когорта: пользователи, зарегистрированные в периоде, которые когда-либо оплатили.
    paid_users_q = select(func.count()).select_from(User).where(User.id.in_(paid_ids))
    # За период: уникальные покупатели с успешной оплатой в выбранном периоде.
    paid_users_period_q = (
        select(func.count(func.distinct(Order.user_id)))
        .join(PaymentAttempt, PaymentAttempt.order_id == Order.id)
        .where(
            PaymentAttempt.status == "succeeded",
            Order.source != "admin",
            Order.user_id.is_not(None),
        )
    )
    paid_orders_period_q = (
        select(func.count(func.distinct(Order.id)))
        .join(PaymentAttempt, PaymentAttempt.order_id == Order.id)
        .where(
            PaymentAttempt.status == "succeeded",
            Order.source != "admin",
        )
    )
    succeeded_order_ids = select(PaymentAttempt.order_id).where(
        PaymentAttempt.status == "succeeded"
    )
    unpaid_orders_period_q = select(func.count(func.distinct(Order.id))).where(
        Order.source != "admin",
        Order.amount_kopecks > 0,
        Order.id.not_in(succeeded_order_ids),
    )
    revenue_q = select(func.coalesce(func.sum(PaymentAttempt.amount_kopecks), 0)).where(
        PaymentAttempt.status == "succeeded"
    )
    refund_q = select(func.coalesce(func.sum(Refund.amount_kopecks), 0)).where(
        Refund.status == "succeeded"
    )
    report_cost_q = select(func.coalesce(func.sum(OrderReport.cost_kopecks), 0))
    video_cost_q = select(func.coalesce(func.sum(OrderVideo.cost_kopecks), 0))
    template_cost_q = select(func.coalesce(func.sum(TemplateRun.cost_kopecks), 0))
    preview_cost_q = select(func.coalesce(func.sum(FreePreview.cost_kopecks), 0)).where(
        or_(
            FreePreview.status == "succeeded",
            and_(FreePreview.status == "failed", FreePreview.cost_kopecks > 0),
        )
    )
    if start is not None:
        registered_q = registered_q.where(User.created_at >= start)
        paid_users_q = paid_users_q.where(User.created_at >= start)
        paid_users_period_q = paid_users_period_q.where(PaymentAttempt.created_at >= start)
        paid_orders_period_q = paid_orders_period_q.where(PaymentAttempt.created_at >= start)
        unpaid_orders_period_q = unpaid_orders_period_q.where(Order.created_at >= start)
    if money_start is not None:
        revenue_q = revenue_q.where(PaymentAttempt.created_at >= money_start)
        refund_q = refund_q.where(Refund.created_at >= money_start)
        report_cost_q = report_cost_q.where(OrderReport.created_at >= money_start)
        video_cost_q = video_cost_q.where(OrderVideo.created_at >= money_start)
        template_cost_q = template_cost_q.where(TemplateRun.created_at >= money_start)
        preview_cost_q = preview_cost_q.where(FreePreview.created_at >= money_start)
    received = int(session.scalar(revenue_q) or 0) - int(session.scalar(refund_q) or 0)
    if received < 0:
        received = 0
    tax = _percent(received, 400)
    fee = _percent(received, 340)
    paid_routerai = (
        int(session.scalar(report_cost_q) or 0)
        + int(session.scalar(video_cost_q) or 0)
        + int(session.scalar(template_cost_q) or 0)
    )
    preview_routerai = int(session.scalar(preview_cost_q) or 0)
    routerai = paid_routerai + preview_routerai
    return FunnelStats(
        site=_distinct(session, SITE, start),
        upload_page=_distinct(session, UPLOAD_PAGE, start),
        uploaded=_distinct(session, PHOTO_UPLOADED, start),
        not_uploaded=session.scalar(missing) or 0,
        registered=session.scalar(registered_q) or 0,
        paid_users=session.scalar(paid_users_q) or 0,
        paid_users_period=session.scalar(paid_users_period_q) or 0,
        paid_orders_period=session.scalar(paid_orders_period_q) or 0,
        unpaid_orders_period=session.scalar(unpaid_orders_period_q) or 0,
        revenue_kopecks=received,
        tax_kopecks=tax,
        robokassa_fee_kopecks=fee,
        routerai_cost_kopecks=routerai,
        preview_routerai_cost_kopecks=preview_routerai,
        paid_routerai_cost_kopecks=paid_routerai,
        net_kopecks=received - tax - fee - routerai,
        photo_rejected=_distinct(session, PHOTO_REJECTED, start),
        photo_reject_reasons=_reasons(session, PHOTO_REJECTED, start),
        pay_step_opened=_distinct(session, PAY_STEP_OPENED, start),
        pay_button_clicked=_distinct(session, PAY_BUTTON_CLICKED, start),
        order_created=_distinct(session, ORDER_CREATED, start),
        payment_url_issued=_distinct(session, PAYMENT_URL_ISSUED, start),
        pdf_downloaded=_distinct(session, PDF_DOWNLOADED, start),
        free_preview_started=_distinct(session, FREE_PREVIEW_STARTED, start),
        free_preview_ready=_distinct(session, FREE_PREVIEW_READY, start),
        free_preview_image_viewed=_distinct(session, FREE_PREVIEW_IMAGE_VIEWED, start),
        free_preview_limited=_distinct(session, FREE_PREVIEW_LIMITED, start),
        free_preview_to_pay=_distinct(session, FREE_PREVIEW_TO_PAY, start),
        checkout_validation_errors=_distinct(session, CHECKOUT_VALIDATION_ERROR, start),
        checkout_validation_error_reasons=_reasons(
            session,
            CHECKOUT_VALIDATION_ERROR,
            start,
            allowed=CHECKOUT_VALIDATION_REASONS,
        ),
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
