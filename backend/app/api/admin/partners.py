"""Админка: партнёрские ссылки блогеров, начисления и выплаты."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.admin.routes import Admin
from app.application.partners import service
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import Partner, PartnerPayout

router = APIRouter(prefix="/admin", tags=["admin"])

DbSession = Annotated[Session, Depends(get_session)]
Period = Literal["today", "week", "month", "all"]


class PartnerRow(BaseModel):
    id: int
    slug: str
    name: str
    percent: int
    note: str
    is_active: bool
    created_at: datetime
    clicks: int
    orders: int
    revenue_kopecks: int
    accrued_kopecks: int
    paid_kopecks: int
    balance_kopecks: int = Field(description="К выплате за всё время: начислено минус выплачено")


class PartnersOut(BaseModel):
    period: Period
    items: list[PartnerRow]


class PartnerOut(BaseModel):
    id: int
    slug: str
    name: str
    percent: int
    note: str
    is_active: bool
    created_at: datetime

    @classmethod
    def of(cls, r: Partner) -> "PartnerOut":
        return cls(
            id=r.id,
            slug=r.slug,
            name=r.name,
            percent=r.percent,
            note=r.note,
            is_active=r.is_active,
            created_at=r.created_at,
        )


class PartnerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")
    percent: int = Field(default=service.DEFAULT_PERCENT, ge=0, le=100)
    note: str = Field(default="", max_length=500)


class PartnerPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    percent: int | None = Field(default=None, ge=0, le=100)
    note: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class PayoutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_kopecks: int = Field(gt=0, le=100_000_000)
    paid_on: date
    note: str = Field(default="", max_length=300)


class PayoutOut(BaseModel):
    id: uuid.UUID
    amount_kopecks: int
    paid_on: date
    note: str
    created_at: datetime

    @classmethod
    def of(cls, r: PartnerPayout) -> "PayoutOut":
        return cls(
            id=r.id,
            amount_kopecks=r.amount_kopecks,
            paid_on=r.paid_on,
            note=r.note,
            created_at=r.created_at,
        )


@router.get("/partners")
def list_partners(session: DbSession, _: Admin, period: Period = "all") -> PartnersOut:
    items = [
        PartnerRow(
            **PartnerOut.of(s.partner).model_dump(),
            clicks=s.clicks,
            orders=s.orders,
            revenue_kopecks=s.revenue_kopecks,
            accrued_kopecks=s.accrued_kopecks,
            paid_kopecks=s.paid_kopecks,
            balance_kopecks=s.balance_kopecks,
        )
        for s in service.stats(session, period)
    ]
    return PartnersOut(period=period, items=items)


@router.post("/partners", status_code=status.HTTP_201_CREATED)
def create_partner(body: PartnerIn, session: DbSession, _: Admin) -> PartnerOut:
    return PartnerOut.of(service.create_partner(session, **body.model_dump()))


@router.patch("/partners/{partner_id}")
def update_partner(partner_id: int, body: PartnerPatch, session: DbSession, _: Admin) -> PartnerOut:
    return PartnerOut.of(
        service.update_partner(session, partner_id, body.model_dump(exclude_unset=True))
    )


@router.get("/partners/{partner_id}/payouts")
def list_payouts(partner_id: int, session: DbSession, _: Admin) -> list[PayoutOut]:
    return [PayoutOut.of(r) for r in service.list_payouts(session, partner_id)]


@router.post("/partners/{partner_id}/payouts", status_code=status.HTTP_201_CREATED)
def add_payout(partner_id: int, body: PayoutIn, session: DbSession, _: Admin) -> PayoutOut:
    return PayoutOut.of(service.add_payout(session, partner_id, **body.model_dump()))


@router.delete("/partners/{partner_id}/payouts/{payout_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_payout(partner_id: int, payout_id: uuid.UUID, session: DbSession, _: Admin) -> Response:
    service.delete_payout(session, partner_id, payout_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
