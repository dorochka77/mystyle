"""Проверки живости и готовности."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_checks

router = APIRouter(tags=["health"])

Check = Callable[[], bool]


@router.get("/health", operation_id="health_live")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def ready(
    response: Response, checks: Annotated[dict[str, Check], Depends(get_checks)]
) -> dict[str, object]:
    results = {name: check() for name, check in checks.items()}
    ok = all(results.values())
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if ok else "degraded", "checks": results}
