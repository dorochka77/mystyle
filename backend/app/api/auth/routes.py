"""Вход по коду из письма, текущий пользователь, выход."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.api.auth.deps import (
    ADMIN_COOKIE,
    CSRF_COOKIE,
    SESSION_COOKIE,
    SessionCookie,
    Store,
    UserId,
    set_cookie,
)
from app.api.deps import AuthDB as DB
from app.api.deps import SettingsDep, get_mailer
from app.api.limits import LOGIN_REQUEST, LOGIN_VERIFY
from app.api.photos.routes import DraftCookie
from app.application.auth.mail import Mailer
from app.application.auth.service import current_user, finish_login, start_login

router = APIRouter(prefix="/auth", tags=["auth"])
MailerDep = Annotated[Mailer, Depends(get_mailer)]


class EmailIn(BaseModel):
    email: str = Field(max_length=320)
    # Две отдельные галочки: политика и согласие на обработку ПДн. Без обеих код не шлём.
    privacy: bool = False
    pd_consent: bool = False


class VerifyIn(BaseModel):
    email: str = Field(max_length=320)
    code: str = Field(pattern=r"^\d{6}$")
    privacy: bool = False
    pd_consent: bool = False


class RequestOut(BaseModel):
    resend_after_s: int


class MeOut(BaseModel):
    email: str


@router.post("/request", dependencies=[Depends(LOGIN_REQUEST)])
def request_login_code(
    settings: SettingsDep, body: EmailIn, session: DB, mailer: MailerDep
) -> RequestOut:
    r = start_login(
        session,
        mailer,
        body.email,
        privacy=body.privacy,
        pd_consent=body.pd_consent,
        secret=settings.secret_key.get_secret_value().encode(),
    )
    return RequestOut(resend_after_s=r.resend_after_s)


@router.post("/verify", dependencies=[Depends(LOGIN_VERIFY)])
def verify_login_code(
    settings: SettingsDep,
    body: VerifyIn,
    request: Request,
    response: Response,
    session: DB,
    store: Store,
    draft: DraftCookie = None,
    old: SessionCookie = None,
) -> MeOut:
    user = finish_login(
        session,
        body.email,
        body.code,
        privacy=body.privacy,
        pd_consent=body.pd_consent,
        draft=draft,
        secret=settings.secret_key.get_secret_value().encode(),
    )
    if old:
        store.delete(old)  # новая сессия при каждом входе
    ttl = settings.session_ttl_days * 86400
    set_cookie(request, response, SESSION_COOKIE, store.create(user.id, ttl), ttl, True)
    set_cookie(request, response, CSRF_COOKIE, secrets.token_urlsafe(32), ttl, False)
    return MeOut(email=user.email)


@router.get("/me")
def me(user_id: UserId, session: DB) -> MeOut:
    return MeOut(email=current_user(session, user_id).email)


@router.post("/logout", status_code=204)
def logout(
    request: Request, response: Response, store: Store, token: SessionCookie = None
) -> Response:
    if token:
        store.delete(token)
    response.status_code = 204
    response.delete_cookie(SESSION_COOKIE, path="/")
    # Токен общий с админкой: выход покупателя не должен ломать её меняющие запросы.
    if not request.cookies.get(ADMIN_COOKIE):
        response.delete_cookie(CSRF_COOKIE, path="/")
    return response


@router.get("/csrf", status_code=204)
def csrf(request: Request, response: Response, settings: SettingsDep) -> Response:
    """Выдаёт CSRF-cookie, если её нет.

    Клиент вызывает это после ответа csrf_failed и повторяет запрос один раз.
    """
    response.status_code = 204
    if not request.cookies.get(CSRF_COOKIE):
        ttl = settings.session_ttl_days * 86400
        set_cookie(request, response, CSRF_COOKIE, secrets.token_urlsafe(32), ttl, False)
    return response
