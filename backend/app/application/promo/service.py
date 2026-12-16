"""Промокоды разбора: админ создаёт код, покупатель получает цену этого кода."""

import re
import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.errors import NotFoundError, RejectedError
from app.infrastructure.persistence.models import Order, Product, PromoCode

CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{1,31}$")
DEFAULT_PRICE_KOPECKS = 15000
RAZBOR_SLUG = "razbor"


def normalize(code: str) -> str:
    return code.strip().upper()


def base_price_kopecks(session: Session) -> int:
    price = session.scalar(select(Product.price_kopecks).where(Product.slug == RAZBOR_SLUG))
    return int(price or 0)


def find_active(session: Session, code: str) -> PromoCode:
    normalized = normalize(code)
    if not CODE_RE.fullmatch(normalized):
        raise RejectedError("promo_invalid")
    row = session.scalar(select(PromoCode).where(PromoCode.code == normalized))
    if row is None or not row.is_active:
        raise RejectedError("promo_invalid")
    return row


def list_codes(session: Session) -> list[tuple[PromoCode, int]]:
    paid = (
        select(Order.promo_code, func.count().label("n"))
        .where(Order.promo_code.is_not(None), Order.paid_at.is_not(None), Order.amount_kopecks > 0)
        .group_by(Order.promo_code)
        .subquery()
    )
    rows = session.execute(
        select(PromoCode, func.coalesce(paid.c.n, 0))
        .outerjoin(paid, paid.c.promo_code == PromoCode.code)
        .order_by(PromoCode.created_at.desc())
    ).all()
    return [(row, int(n)) for row, n in rows]


def create_code(session: Session, code: str, note: str, price_kopecks: int) -> PromoCode:
    normalized = normalize(code)
    if not CODE_RE.fullmatch(normalized):
        raise RejectedError("promo_code_invalid")
    if price_kopecks <= 0:
        raise RejectedError("promo_price_invalid")
    exists = session.scalar(select(PromoCode.id).where(PromoCode.code == normalized))
    if exists is not None:
        raise RejectedError("promo_code_taken")
    row = PromoCode(
        id=uuid.uuid4(),
        code=normalized,
        note=note.strip(),
        price_kopecks=price_kopecks,
        is_active=True,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def update_code(
    session: Session,
    promo_id: uuid.UUID,
    *,
    note: str | None = None,
    price_kopecks: int | None = None,
    is_active: bool | None = None,
) -> PromoCode:
    row = session.get(PromoCode, promo_id)
    if row is None:
        raise NotFoundError("not_found")
    if note is not None:
        row.note = note.strip()
    if price_kopecks is not None:
        if price_kopecks <= 0:
            raise RejectedError("promo_price_invalid")
        row.price_kopecks = price_kopecks
    if is_active is not None:
        row.is_active = is_active
    session.commit()
    session.refresh(row)
    return row


def created_at(row: PromoCode) -> datetime:
    return row.created_at
