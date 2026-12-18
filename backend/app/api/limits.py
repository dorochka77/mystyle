"""HTTP rate-limit policy, isolated from the Redis counter implementation."""

import logging
import time
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.api.deps import get_limiter
from app.application.limits import Limiter, LimitUnavailableError

log = logging.getLogger(__name__)
LimiterDep = Annotated[Limiter, Depends(get_limiter)]


def client_ip(request: Request) -> str:
    # Caddy сам ставит X-Forwarded-For, uvicorn с --proxy-headers кладёт его в client.host.
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, *rules: tuple[int, int]) -> Callable[[Request, Limiter], None]:
    """rules — пары (сколько запросов, за сколько секунд). Превышение — 429 too_many_requests."""

    def dep(request: Request, limiter: LimiterDep) -> None:
        ip = client_ip(request)
        for limit, window_s in rules:
            try:
                count = limiter.hit(f"{bucket}:{window_s}:{ip}", window_s)
            except LimitUnavailableError as e:
                # Redis лёг — пропускаем: лучше пустить, чем уронить сайт.
                log.warning("rate limit unavailable: %s", e)
                return
            if count > limit:
                retry = window_s - int(time.time()) % window_s
                raise HTTPException(
                    status_code=429,
                    detail="too_many_requests",
                    headers={"Retry-After": str(retry)},
                )

    return dep


# Лимиты на один IP. Сверх лимитов по почте в auth/service.py.
LOGIN_REQUEST = rate_limit("auth_request", (5, 60), (20, 3600))
LOGIN_VERIFY = rate_limit("auth_verify", (10, 60), (40, 3600))
PHOTO_UPLOAD = rate_limit("photo_upload", (10, 60), (60, 3600))
PHOTO_UPLOAD_FALLBACK = rate_limit("photo_upload_fallback", (10, 60), (60, 3600))
PHOTO_UPLOAD_CHUNK = rate_limit("photo_upload_chunk", (120, 60), (600, 3600))
PROMO_CHECK = rate_limit("promo_check", (10, 60), (40, 3600))
ORDER_CREATE = rate_limit("order_create", (10, 60), (40, 3600))
ADMIN_LOGIN = rate_limit("admin_login", (5, 60), (30, 3600))
FREE_PREVIEW = rate_limit("free_preview", (5, 60), (20, 3600))
