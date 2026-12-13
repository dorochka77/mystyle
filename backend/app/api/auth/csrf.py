"""CSRF double-submit: при входе меняющий запрос должен повторить токен из cookie в заголовке."""

import secrets

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.api.auth.deps import ADMIN_COOKIE, CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE

SAFE = {"GET", "HEAD", "OPTIONS"}
# Вход и выход сами ставят и снимают cookie, без заголовка: иначе потерянная cookie запрёт выход.
# Переход по ссылке блогера вызывает и вошедший посетитель: запрос только ставит cookie партнёра.
EXEMPT = ("/api/auth/", "/api/admin/login", "/api/admin/logout", "/api/partners/click")


class CsrfMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        if (
            request.method not in SAFE
            and path.startswith("/api/")
            and not path.startswith(EXEMPT)
            and (request.cookies.get(SESSION_COOKIE) or request.cookies.get(ADMIN_COOKIE))
        ):
            cookie = request.cookies.get(CSRF_COOKIE) or ""
            header = request.headers.get(CSRF_HEADER) or ""
            if not cookie or not secrets.compare_digest(cookie, header):
                return JSONResponse({"detail": "csrf_failed"}, status_code=403)
        return await call_next(request)
