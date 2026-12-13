"""Партнёрские ссылки блогеров: переход, привязка заказа, начисления и выплаты.

Только личная ссылка `?ref=slug`: промокодов и скидок нет, цена клиента не меняется.
Блогеру идёт процент с каждого реально оплаченного разбора (платёж succeeded, сумма
подтверждена Robokassa). Не считаются: бесплатные заказы, доплата «Образ в других цветах»,
возвращённые деньги. Выплаты владелец делает сам, здесь только учёт.
"""

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.funnel.service import MOSCOW, moscow_day
from app.application.reporting.queries import period_start
from app.domain.errors import ConflictError, NotFoundError, RejectedError
from app.domain.orders.entities import Order as OrderRecord
from app.domain.razbor.entities import RAZBOR_SLUG, colors_marker
from app.infrastructure.persistence.models import (
    Order,
    Partner,
    PartnerClick,
    PartnerOrder,
    PartnerPayout,
    PaymentAttempt,
    Refund,
)

REF_COOKIE = "vg_ref"
REF_COOKIE_MAX_AGE = 30 * 24 * 3600
DEFAULT_PERCENT = 50

log = logging.getLogger(__name__)
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


@dataclass(frozen=True)
class PartnerStats:
    partner: Partner
    clicks: int
    orders: int
    revenue_kopecks: int
    accrued_kopecks: int
    paid_kopecks: int
    # Баланс за всё время, не зависит от фильтра по периоду: начислено минус выплачено.
    balance_kopecks: int


def valid_slug(slug: str | None) -> bool:
    return slug is not None and SLUG_RE.fullmatch(slug) is not None


def accrual(amount_kopecks: int, percent: int) -> int:
    """Доля блогера с одного оплаченного заказа, округление до копейки."""
    return (amount_kopecks * percent + 50) // 100


def _clean_percent(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
        raise RejectedError("partner_percent_invalid")
    return value


def _clean_name(value: object) -> str:
    name = str(value or "").strip()
    if not name or len(name) > 120:
        raise RejectedError("partner_name_invalid")
    return name


def _clean_note(value: object) -> str:
    note = str(value or "").strip()
    if len(note) > 500:
        raise RejectedError("partner_note_too_long")
    return note


def create_partner(
    session: Session, *, name: str, slug: str, percent: int = DEFAULT_PERCENT, note: str = ""
) -> Partner:
    if not valid_slug(slug):
        raise RejectedError("partner_slug_invalid")
    record = Partner(
        slug=slug,
        name=_clean_name(name),
        percent=_clean_percent(percent),
        note=_clean_note(note),
        is_active=True,
    )
    session.add(record)
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        raise ConflictError("partner_slug_taken") from e
    return record


def get_partner(session: Session, partner_id: int) -> Partner:
    record = session.get(Partner, partner_id)
    if record is None:
        raise NotFoundError("partner_not_found")
    return record


def update_partner(session: Session, partner_id: int, changes: dict[str, object]) -> Partner:
    """Процент меняет только будущие заказы: у привязанных он уже записан. Адрес не меняется."""
    record = get_partner(session, partner_id)
    if "name" in changes:
        record.name = _clean_name(changes["name"])
    if "percent" in changes:
        record.percent = _clean_percent(changes["percent"])
    if "note" in changes:
        record.note = _clean_note(changes["note"])
    if "is_active" in changes:
        record.is_active = bool(changes["is_active"])
    session.commit()
    return record


def active_partner(session: Session, slug: str | None) -> Partner | None:
    if not valid_slug(slug):
        return None
    record = session.scalar(select(Partner).where(Partner.slug == slug))
    return record if record is not None and record.is_active else None


def record_click(
    session: Session, partner: Partner, visitor_hash: str, now: datetime | None = None
) -> bool:
    """Один клик на посетителя, партнёра и московские сутки. True — клик записан впервые."""
    now = now or datetime.now(UTC)
    insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
    result = session.execute(
        insert(PartnerClick)
        .values(
            id=uuid.uuid4(),
            partner_id=partner.id,
            visitor_hash=visitor_hash,
            day=moscow_day(now),
            created_at=now,
        )
        .on_conflict_do_nothing(index_elements=["partner_id", "visitor_hash", "day"])
    )
    session.commit()
    return bool(result.rowcount)  # type: ignore[attr-defined]


def attribute_order(session: Session, order_id: uuid.UUID, slug: str | None) -> bool:
    """Привязать неоплаченный платный разбор к блогеру по последней ссылке посетителя.

    Бесплатные заказы, доплата и чужие товары не привязываются. Пока заказ не оплачен,
    новая ссылка перепривязывает его (срабатывает последний переход). Оплаченный не меняется.
    """
    order = session.get(Order, order_id)
    if (
        order is None
        or order.product_slug != RAZBOR_SLUG
        or order.source != "customer"
        or order.status != "awaiting_payment"
        or order.amount_kopecks <= 0
        or (order.recipe_snapshot or {}).get("free")
    ):
        return False
    partner = active_partner(session, slug)
    if partner is None:
        return False
    link = session.scalar(select(PartnerOrder).where(PartnerOrder.order_id == order.id))
    if link is None:
        session.add(PartnerOrder(order_id=order.id, partner_id=partner.id, percent=partner.percent))
    else:
        link.partner_id = partner.id
        link.percent = partner.percent
    session.commit()
    return True


def _paid_rows(
    session: Session, partner_id: int | None, start: datetime | None
) -> list[tuple[int, int, int]]:
    """(partner_id, сумма оплаты, процент) по оплаченным привязанным заказам за период."""
    refunded = select(Refund.order_id).where(Refund.status == "succeeded")
    query = (
        select(
            Order.id,
            PartnerOrder.partner_id,
            PaymentAttempt.amount_kopecks,
            PartnerOrder.percent,
            Order.recipe_snapshot,
            func.coalesce(Order.paid_at, PaymentAttempt.updated_at),
        )
        .join(Order, Order.id == PartnerOrder.order_id)
        .join(PaymentAttempt, PaymentAttempt.order_id == Order.id)
        .where(
            PaymentAttempt.status == "succeeded",
            PaymentAttempt.amount_kopecks > 0,
            Order.product_slug == RAZBOR_SLUG,
            Order.source == "customer",
            Order.id.not_in(refunded),
        )
    )
    if partner_id is not None:
        query = query.where(PartnerOrder.partner_id == partner_id)
    rows: list[tuple[int, int, int]] = []
    seen: set[uuid.UUID] = set()
    for order_id, pid, amount, percent, snapshot, paid_at in session.execute(query):
        if order_id in seen or (snapshot or {}).get("free"):
            continue
        seen.add(order_id)
        if start is not None and _aware(paid_at) < start:
            continue
        rows.append((pid, amount, percent))
    return rows


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _payout_sums(session: Session, start: datetime | None) -> dict[int, int]:
    query = select(
        PartnerPayout.partner_id, func.coalesce(func.sum(PartnerPayout.amount_kopecks), 0)
    )
    if start is not None:
        query = query.where(PartnerPayout.paid_on >= start.astimezone(MOSCOW).date())
    return {
        pid: int(total) for pid, total in session.execute(query.group_by(PartnerPayout.partner_id))
    }


def stats(session: Session, period: str, now: datetime | None = None) -> list[PartnerStats]:
    """Таблица партнёров: за период клики, оплаты, начислено, выплачено; баланс за всё время."""
    start = period_start(period, now or datetime.now(UTC))
    clicks_q = select(PartnerClick.partner_id, func.count()).group_by(PartnerClick.partner_id)
    if start is not None:
        clicks_q = clicks_q.where(PartnerClick.created_at >= start)
    clicks = {pid: int(n) for pid, n in session.execute(clicks_q)}
    period_rows = _paid_rows(session, None, start)
    all_rows = period_rows if start is None else _paid_rows(session, None, None)
    paid_period = _payout_sums(session, start)
    paid_all = paid_period if start is None else _payout_sums(session, None)
    result: list[PartnerStats] = []
    for partner in session.scalars(
        select(Partner).order_by(Partner.created_at.desc(), Partner.id.desc())
    ):
        mine = [(a, p) for pid, a, p in period_rows if pid == partner.id]
        accrued_all = sum(accrual(a, p) for pid, a, p in all_rows if pid == partner.id)
        result.append(
            PartnerStats(
                partner=partner,
                clicks=clicks.get(partner.id, 0),
                orders=len(mine),
                revenue_kopecks=sum(a for a, _ in mine),
                accrued_kopecks=sum(accrual(a, p) for a, p in mine),
                paid_kopecks=paid_period.get(partner.id, 0),
                balance_kopecks=accrued_all - paid_all.get(partner.id, 0),
            )
        )
    return result


def balance(session: Session, partner_id: int) -> int:
    accrued = sum(accrual(a, p) for _, a, p in _paid_rows(session, partner_id, None))
    paid = _payout_sums(session, None).get(partner_id, 0)
    return accrued - paid


def add_payout(
    session: Session, partner_id: int, *, amount_kopecks: int, paid_on: date, note: str = ""
) -> PartnerPayout:
    """Отметить выплату. Больше, чем сейчас к выплате, нельзя: так ловим опечатку в сумме."""
    get_partner(session, partner_id)
    if amount_kopecks <= 0:
        raise RejectedError("payout_amount_invalid")
    if amount_kopecks > balance(session, partner_id):
        raise ConflictError("payout_exceeds_balance")
    record = PartnerPayout(
        partner_id=partner_id,
        amount_kopecks=amount_kopecks,
        paid_on=paid_on,
        note=_clean_note(note)[:300],
    )
    session.add(record)
    session.commit()
    return record


def list_payouts(session: Session, partner_id: int) -> list[PartnerPayout]:
    get_partner(session, partner_id)
    return list(
        session.scalars(
            select(PartnerPayout)
            .where(PartnerPayout.partner_id == partner_id)
            .order_by(PartnerPayout.paid_on.desc(), PartnerPayout.created_at.desc())
        )
    )


def delete_payout(session: Session, partner_id: int, payout_id: uuid.UUID) -> None:
    record = session.get(PartnerPayout, payout_id)
    if record is None or record.partner_id != partner_id:
        raise NotFoundError("payout_not_found")
    session.delete(record)
    session.commit()


def alert_line(order: OrderRecord, kopecks: int) -> str:
    """Строка о блогере для Telegram-уведомления об оплате разбора, с переводом строки в начале.

    Только оплаченный разбор, привязанный к партнёру: без доплаты «Образ в других цветах»
    и без бесплатных заказов. Процент берётся из записи заказа, сумма начисления считается
    так же, как в админке. Отдельная сессия, чтобы не трогать транзакцию оплаты.
    Любой сбой даёт пустую строку: уведомление уходит как раньше, оплата не страдает.
    """
    try:
        if (
            order.product_slug != RAZBOR_SLUG
            or kopecks <= 0
            or (order.recipe_snapshot or {}).get("free")
            or colors_marker(order.recipe_snapshot)
        ):
            return ""
        from app.infrastructure.persistence.session import get_sessionmaker

        with get_sessionmaker()() as db:
            row = db.execute(
                select(Partner.name, Partner.slug, PartnerOrder.percent)
                .join(PartnerOrder, PartnerOrder.partner_id == Partner.id)
                .where(PartnerOrder.order_id == order.id)
            ).first()
        if row is None:
            return ""
        name, slug, percent = row
        share = f"{accrual(kopecks, percent) / 100:.2f}".replace(".", ",")
        return f"\n🤝 По ссылке блогера: {name} ({slug}), ему {percent}%: {share} ₽"
    except Exception:
        log.warning("partner alert line failed", exc_info=True)
        return ""
