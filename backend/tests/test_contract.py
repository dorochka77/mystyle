"""Контракт API: openapi.json в репозитории совпадает с приложением и полон."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import create_app
from openapi_dump import render

ROOT = Path(__file__).resolve().parents[1]
ROLES = {"guest", "buyer", "admin", "secret_link", "provider_webhook"}


@pytest.fixture(scope="module")
def schema() -> dict:  # type: ignore[type-arg]
    return create_app().openapi()


def operations(schema: dict):  # type: ignore[no-untyped-def,type-arg]
    for path, item in schema["paths"].items():
        for method, op in item.items():
            yield path, method, op


def test_committed_openapi_matches_app() -> None:
    assert (ROOT / "openapi.json").read_text(encoding="utf-8") == render()


def test_every_operation_is_named_tagged_and_has_roles(schema: dict) -> None:  # type: ignore[type-arg]
    ids = []
    for path, method, op in operations(schema):
        assert path.startswith("/api/")
        assert "/v1/" not in path
        assert op.get("operationId"), (path, method)
        assert op.get("tags"), (path, method)
        assert op["x-roles"], (path, method)
        assert set(op["x-roles"]) <= ROLES, (path, method)
        assert op["responses"]["default"]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ErrorOut"
        }
        ids.append(op["operationId"])
    assert len(ids) == len(set(ids))


def test_status_enums_are_published(schema: dict) -> None:  # type: ignore[type-arg]
    names = schema["components"]["schemas"]
    for enum in (
        "OrderStatus",
        "PaymentAttemptStatus",
        "GenerationStatus",
        "RefundRecordStatus",
        "ShareState",
    ):
        assert names[enum]["enum"], enum
    assert "HTTPValidationError" not in names


def test_roles_of_sensitive_operations(schema: dict) -> None:  # type: ignore[type-arg]
    ops = {op["operationId"]: op for _, _, op in operations(schema)}
    assert ops["payments_robokassa_result"]["x-roles"] == ["provider_webhook"]
    assert ops["admin_refund_order"]["x-roles"] == ["admin"]
    # Оформление и оплата — только после входа, как и в самом сценарии.
    assert ops["orders_create_order"]["x-roles"] == ["buyer"]
    assert ops["orders_resume_payment"]["x-roles"] == ["buyer"]
    assert {"admin": [], "csrf": []} in ops["admin_refund_order"]["security"]
    assert ops["orders_get_shared_video"]["x-roles"] == ["secret_link"]
    assert "302" in ops["orders_get_order_video"]["responses"]


def test_validation_error_uses_unified_format() -> None:
    client = TestClient(create_app())
    r = client.post("/api/auth/request", json={"email": 5})
    assert r.status_code == 422
    body = r.json()
    assert body["detail"] == "validation_failed"
    assert all(set(e) == {"loc", "type", "msg"} for e in body["errors"])
    assert "5" not in json.dumps(body["errors"])


def test_docs_open_outside_production() -> None:
    client = TestClient(create_app())
    assert client.get("/api/openapi.json").status_code == 200
    assert client.get("/api/docs").status_code == 200


def test_unexpected_error_is_json_500() -> None:
    from fastapi.testclient import TestClient

    from main import create_app

    app = create_app()

    @app.get("/api/__boom")
    def boom() -> None:
        raise RuntimeError("secret infrastructure detail")

    r = TestClient(app, raise_server_exceptions=False).get("/api/__boom")
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("application/json")
    assert r.json() == {"detail": "internal_error"}
    assert "secret" not in r.text
