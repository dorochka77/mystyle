"""Кто сейчас вошёл. Без входа — None, сайт работает и для черновика."""

import uuid
from typing import Annotated

from fastapi import Cookie, Depends, Request, Response

from app.api.deps import auth_repository, get_session_store
from app.application.auth.ports import Repository as AuthRepository
from app.application.auth.sessions import SessionStore

SESSION_COOKIE = "vg_session"
CSRF_COOKIE = "vg_csrf"
ADMIN_COOKIE = "vg_admin"
CSRF_HEADER = "X-CSRF-Token"

Store = Annotated[SessionStore, Depends(get_session_store)]
SessionCookie = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


def current_user_id(
    store: Store,
    repo: Annotated[AuthRepository, Depends(auth_repository)],
    token: SessionCookie = None,
) -> uuid.UUID | None:
    if not token or not 20 <= len(token) <= 100:
        return None
    user_id = store.get(token)
    if user_id is None:
        return None
    # Сессия могла пережить удалённого пользователя: тогда это гость, иначе загрузка падает на FK.
    if repo.get_user(user_id) is None:
        store.delete(token)
        return None
    return user_id


UserId = Annotated[uuid.UUID | None, Depends(current_user_id)]


def set_cookie(
    request: Request, response: Response, name: str, value: str, max_age: int, http_only: bool
) -> None:
    # Secure — когда пришли по HTTPS. Пока сайт открыт по IP без HTTPS, иначе cookie не вернётся.
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        httponly=http_only,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
