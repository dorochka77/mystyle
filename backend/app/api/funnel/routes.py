"""Публичный маячок воронки: сайт и страница загрузки фото."""

from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.auth.deps import set_cookie
from app.api.limits import rate_limit
from app.application.funnel import service
from app.infrastructure.alerts import safe_alert
from app.infrastructure.persistence.deps import get_session

router = APIRouter(tags=["funnel"])

DbSession = Annotated[Session, Depends(get_session)]
VisitorCookie = Annotated[str | None, Cookie(alias=service.VISITOR_COOKIE)]
FUNNEL = rate_limit("funnel", (60, 60), (600, 3600))


class FunnelIn(BaseModel):
    step: Literal["site", "upload_page"]


def remember_visitor(request: Request, response: Response, current: str | None) -> str:
    token = service.visitor_token(current)
    set_cookie(
        request,
        response,
        service.VISITOR_COOKIE,
        token,
        service.VISITOR_COOKIE_MAX_AGE,
        True,
    )
    return token


@router.post("/funnel", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(FUNNEL)])
def track(
    body: FunnelIn,
    request: Request,
    session: DbSession,
    visitor: VisitorCookie = None,
) -> Response:
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    token = remember_visitor(request, out, visitor)
    if not service.is_bot(request.headers.get("user-agent")):
        visitor_hash = service.token_hash(token)
        service.record(session, visitor_hash, body.step)
        if body.step == service.UPLOAD_PAGE:
            # Один и тот же посетитель за 10 минут не шлёт повтор, если обновил страницу.
            safe_alert(
                "👀 Открыл загрузку фото",
                dedupe=f"upload_page:{visitor_hash}",
            )
    return out
