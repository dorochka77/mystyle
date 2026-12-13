"""Публичный переход по ссылке блогера: `/?ref=slug`. Запоминаем партнёра на 30 дней."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.auth.deps import set_cookie
from app.api.funnel.routes import VisitorCookie, remember_visitor
from app.api.limits import rate_limit
from app.application.funnel import service as funnel
from app.application.partners import service
from app.infrastructure.persistence.deps import get_session

router = APIRouter(tags=["partners"])

DbSession = Annotated[Session, Depends(get_session)]
CLICK = rate_limit("partner_click", (30, 60), (300, 3600))


class ClickIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(min_length=1, max_length=40)


@router.post(
    "/partners/click",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(CLICK)],
    summary="Переход по ссылке блогера",
    description=(
        "Всегда 204: чужим ссылкам не подсказываем, есть ли такой блогер. Для известного "
        "включённого блогера ставит cookie на 30 дней (последний переход побеждает) и "
        "записывает не больше одного клика на посетителя в сутки. Боты не считаются."
    ),
)
def click(
    body: ClickIn,
    request: Request,
    session: DbSession,
    visitor: VisitorCookie = None,
) -> Response:
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    if funnel.is_bot(request.headers.get("user-agent")):
        return out
    partner = service.active_partner(session, body.ref)
    if partner is None:
        return out
    token = remember_visitor(request, out, visitor)
    set_cookie(request, out, service.REF_COOKIE, partner.slug, service.REF_COOKIE_MAX_AGE, True)
    service.record_click(session, partner, funnel.token_hash(token))
    return out
