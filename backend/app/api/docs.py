"""Swagger и схема API. В production — только после входа в админку."""

from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from app.api.admin.routes import require_admin


def docs_router(app: FastAPI, *, admin_only: bool) -> APIRouter:
    guard: list[Any] = [Depends(require_admin)] if admin_only else []
    router = APIRouter(include_in_schema=False, dependencies=guard)

    @router.get("/openapi.json")
    def openapi() -> JSONResponse:
        return JSONResponse(app.openapi(), headers={"Cache-Control": "no-store"})

    @router.get("/docs")
    def docs(request: Request) -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=str(request.url_for("openapi").path),
            title="MyFace Style API",
        )

    return router
