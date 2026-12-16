"""Проверка промокода до оплаты: показывает цену, заказ не создаёт."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.limits import PROMO_CHECK
from app.application.promo import service
from app.infrastructure.persistence.deps import get_session

router = APIRouter(tags=["promo"])
DbSession = Annotated[Session, Depends(get_session)]


class PromoCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)


class PromoCheckOut(BaseModel):
    code: str
    price_rub: int
    base_price_rub: int


# Лимит: без него коды можно перебирать.
@router.post("/promo/check", dependencies=[Depends(PROMO_CHECK)])
def check_promo(body: PromoCheckIn, session: DbSession) -> PromoCheckOut:
    promo = service.find_active(session, body.code)
    return PromoCheckOut(
        code=promo.code,
        price_rub=promo.price_kopecks // 100,
        base_price_rub=service.base_price_kopecks(session) // 100,
    )
