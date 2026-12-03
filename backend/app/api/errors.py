"""Единый формат ошибок: {"detail": "<код>"}; для 422 проверки ещё и "errors"."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.errors import AppError
from app.domain.payments.provider import ProviderError

log = logging.getLogger(__name__)


async def _app_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return JSONResponse({"detail": exc.code}, status_code=exc.status)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Без значений из запроса: в них могут быть персональные данные.
    errors = [
        {"loc": list(e.get("loc", ())), "type": e.get("type", ""), "msg": e.get("msg", "")}
        for e in exc.errors()
    ]
    return JSONResponse({"detail": "validation_failed", "errors": errors}, status_code=422)


async def _provider_error(_: Request, exc: Exception) -> JSONResponse:
    # Платёжка недоступна или не настроена: клиент повторит позже, деньги не тронуты.
    log.warning("payment provider error: %s", exc)
    return JSONResponse({"detail": "payment_provider_unavailable"}, status_code=503)


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Трассировка только в журнал сервера; клиенту — безопасный машинный код.
    log.error(
        "unexpected error %s %s",
        request.method,
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse({"detail": "internal_error"}, status_code=500)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(ProviderError, _provider_error)
    # Последний рубеж: неожиданная ошибка тоже отвечает единым JSON-форматом.
    app.add_exception_handler(Exception, _unexpected_error)
