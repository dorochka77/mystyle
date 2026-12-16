"""Админка: промокоды разбора и бесплатный доступ пользователя."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.admin.routes import Admin
from app.application.promo import service
from app.domain.errors import NotFoundError
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import PromoCode, User

router = APIRouter(prefix="/admin", tags=["admin"])
DbSession = Annotated[Session, Depends(get_session)]


class PromoOut(BaseModel):
    id: uuid.UUID
    code: str
    note: str
    price_rub: int
    is_active: bool
    created_at: datetime
    paid_orders: int = 0

    @classmethod
    def of(cls, row: PromoCode, paid_orders: int = 0) -> "PromoOut":
        return cls(
            id=row.id,
            code=row.code,
            note=row.note,
            price_rub=row.price_kopecks // 100,
            is_active=row.is_active,
            created_at=row.created_at,
            paid_orders=paid_orders,
        )


class PromoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=32)
    note: str = Field(default="", max_length=200)
    price_rub: int = Field(default=150, ge=1, le=100_000)


class PromoPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=200)
    price_rub: int | None = Field(default=None, ge=1, le=100_000)
    is_active: bool | None = None


class FreeAccessIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    free_access: bool


class FreeAccessOut(BaseModel):
    id: uuid.UUID
    email: str
    free_access: bool


@router.get("/promo-codes")
def list_promos(session: DbSession, _: Admin) -> list[PromoOut]:
    return [PromoOut.of(row, paid) for row, paid in service.list_codes(session)]


@router.post("/promo-codes", status_code=status.HTTP_201_CREATED)
def create_promo(body: PromoIn, session: DbSession, _: Admin) -> PromoOut:
    row = service.create_code(session, body.code, body.note, body.price_rub * 100)
    return PromoOut.of(row)


@router.patch("/promo-codes/{promo_id}")
def patch_promo(promo_id: uuid.UUID, body: PromoPatch, session: DbSession, _: Admin) -> PromoOut:
    row = service.update_code(
        session,
        promo_id,
        note=body.note,
        price_kopecks=None if body.price_rub is None else body.price_rub * 100,
        is_active=body.is_active,
    )
    return PromoOut.of(row)


@router.patch("/users/{user_id}/free-access")
def set_free_access(
    user_id: uuid.UUID, body: FreeAccessIn, session: DbSession, _: Admin
) -> FreeAccessOut:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("not_found")
    user.free_access = body.free_access
    session.commit()
    return FreeAccessOut(id=user.id, email=user.email, free_access=user.free_access)
