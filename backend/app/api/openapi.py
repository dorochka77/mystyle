"""Контракт API: operationId, роли доступа, единый формат ошибок и общие правила.

Схема собирается из маршрутов и дописывается здесь же, чтобы backend/openapi.json
(генерируемый, лежит в репозитории) был полным описанием для фронта и проверок.
"""

from typing import Any, cast

from fastapi import FastAPI, routing
from fastapi.dependencies.models import Dependant
from fastapi.openapi.utils import _get_api_route_for_openapi, get_openapi
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field

from app.api.auth.deps import ADMIN_COOKIE, CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE
from app.domain.photos.drafts import DRAFT_COOKIE

DESCRIPTION = f"""
Публичный API MyFace Style. Все пути под `/api`, версии в пути нет: совместимость держит
этот контракт (`backend/openapi.json`), клиент фронта генерируется из него.

**Деньги.** Поля `*_rub` — целые рубли, `*_kopecks` — целые копейки, валюта только RUB.
Дробных сумм и float в деньгах нет (кроме справочных `*_rub` в админских отчётах).

**Время.** ISO 8601 с часовым поясом, сервер отдаёт UTC.

**Ошибки.** Любой ответ 4xx/5xx — `{{"detail": "<код>"}}`; код машинный, текст
показывает фронт. Ошибка проверки тела/параметров — 422 с `detail: "validation_failed"`
и списком `errors`.

**Роли** (поле `x-roles` у операции):
- `guest` — без входа; черновик фото держит cookie `{DRAFT_COOKIE}`.
- `buyer` — вошедший покупатель, cookie `{SESSION_COOKIE}`.
- `admin` — оператор, cookie `{ADMIN_COOKIE}`.
- `secret_link` — получатель видео по секретной ссылке `/share/{{token}}`.
- `provider_webhook` — Robokassa ResultURL, только её адреса.

**CSRF.** Меняющий запрос (POST/PATCH/PUT/DELETE) с cookie `{SESSION_COOKIE}` или
`{ADMIN_COOKIE}` повторяет значение cookie `{CSRF_COOKIE}` в заголовке `{CSRF_HEADER}`.
Исключения: вход/выход и уведомления Robokassa.

**Файлы.** Фото загружаются напрямую в хранилище по подписанной форме (операция
`photos_start_upload`), сервер затем проверяет файл. Видео и картинки отдаются
редиректом 302 на короткоживущую подписанную ссылку.

**Фоновые задачи.** Генерация видео идёт в фоне; её ход виден по статусу заказа
(`OrderStatus`) и запуска песочницы (`GenerationStatus`). Опрашивать заказ можно,
он читается только из БД.

**Списки.** Админские списки — страницы `limit`/`offset` с `total`. Кабинет
покупателя отдаёт последние 50 заказов.
"""

MUTATING = {"post", "put", "patch", "delete"}


class ErrorOut(BaseModel):
    """Единый формат ошибки."""

    detail: str = Field(examples=["not_found"], description="Машинный код ошибки")
    errors: list[dict[str, Any]] | None = Field(
        default=None, description="Только для 422 validation_failed: что не прошло проверку"
    )


def operation_id(route: APIRoute) -> str:
    tag = str(route.tags[0]) if route.tags else "api"
    return route.name if route.name.startswith(tag + "_") else f"{tag}_{route.name}"


def _calls(dependant: Dependant) -> set[str]:
    names = {getattr(dependant.call, "__name__", "")}
    for sub in dependant.dependencies:
        names |= _calls(sub)
    return names


# Явные роли операции: бизнес-правило доступа сильнее догадки по зависимостям.
# Пример: заказ можно начать с черновиком фото, но оформить и оплатить — только после входа.
EXPLICIT_ROLES = "x-roles"


def roles(route: APIRoute) -> list[str]:
    explicit = (route.openapi_extra or {}).get(EXPLICIT_ROLES)
    if explicit:
        return list(explicit)
    path = route.path_format
    calls = _calls(route.dependant)
    if path.startswith("/api/payments/"):
        return ["provider_webhook"]
    if path.startswith("/api/share/"):
        return ["secret_link"]
    if "require_admin" in calls:
        return ["admin"]
    if "current_user_id" in calls or "require_user" in calls:
        cookies = {p.alias for p in route.dependant.cookie_params}
        return ["guest", "buyer"] if DRAFT_COOKIE in cookies else ["buyer"]
    return ["guest"]


def _security(role_list: list[str], method: str) -> list[dict[str, list[str]]]:
    csrf = method in MUTATING
    out: list[dict[str, list[str]]] = []
    if "buyer" in role_list:
        out.append({"session": [], "csrf": []} if csrf else {"session": []})
    if "admin" in role_list:
        out.append({"admin": [], "csrf": []} if csrf else {"admin": []})
    if "guest" in role_list or not out:
        out.append({})
    return out


REDIRECT = {
    "description": "Редирект на короткоживущую подписанную ссылку на файл",
    "headers": {"Location": {"schema": {"type": "string", "format": "uri"}}},
}


def _redirects(route: APIRoute) -> bool:
    # Отдача файлов: обработчик возвращает голый Response с 302 (redirect_to).
    from fastapi import Response

    return route.response_model is None and route.endpoint.__annotations__.get("return") is Response


def api_routes(app: FastAPI) -> list[APIRoute]:
    """Маршруты в том виде, в каком их видит генератор схемы (с префиксами роутеров)."""
    found: list[APIRoute] = []
    for context in routing.iter_route_contexts(app.routes):
        route = _get_api_route_for_openapi(context)
        if route is not None:
            found.append(cast(APIRoute, route))
    return found


def build_openapi(app: FastAPI) -> dict[str, Any]:
    schema = get_openapi(
        title="MyFace Style API",
        version="1.0.0",
        description=DESCRIPTION,
        routes=app.routes,
    )
    components = schema.setdefault("components", {})
    schemas = components.setdefault("schemas", {})
    schemas["ErrorOut"] = ErrorOut.model_json_schema(ref_template="#/components/schemas/{model}")
    schemas.pop("HTTPValidationError", None)
    schemas.pop("ValidationError", None)
    components["securitySchemes"] = {
        "session": {"type": "apiKey", "in": "cookie", "name": SESSION_COOKIE},
        "admin": {"type": "apiKey", "in": "cookie", "name": ADMIN_COOKIE},
        "csrf": {"type": "apiKey", "in": "header", "name": CSRF_HEADER},
    }
    error = {
        "description": "Ошибка (единый формат)",
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorOut"}}},
    }
    by_id = {r.operation_id or operation_id(r): r for r in api_routes(app)}
    for item in schema.get("paths", {}).values():
        for method, op in item.items():
            route = by_id[op["operationId"]]
            role_list = roles(route)
            op["x-roles"] = role_list
            op["security"] = _security(role_list, method)
            responses = op.setdefault("responses", {})
            if "422" in responses:
                responses["422"] = {**error, "description": "validation_failed или бизнес-отказ"}
            responses.setdefault("default", error)
            if method == "get" and route.response_class is not None and _redirects(route):
                responses.pop("200", None)
                responses["302"] = REDIRECT
            for code, resp in responses.items():
                if code.startswith(("4", "5")) and "content" not in resp:
                    resp["content"] = error["content"]
    return schema


def install_openapi(app: FastAPI) -> None:
    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            app.openapi_schema = build_openapi(app)
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]
