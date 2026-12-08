import io
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.photos.routes import get_photo_repo
from app.domain.photos.drafts import DRAFT_COOKIE, token_hash
from app.infrastructure.auth.sessions import (
    MemorySessionStore,
    get_admin_session_store,
    get_session_store,
)
from app.infrastructure.config import get_settings
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import (
    NalogSession,
    Order,
    OrderPhoto,
    OrderVideo,
    PaymentAttempt,
    Photo,
    TemplateRun,
    User,
)
from app.infrastructure.persistence.session import Base
from app.infrastructure.photos.repo import SqlPhotoRepo
from app.infrastructure.photos.s3 import MemoryStorage, get_storage
from main import create_app
from tests.fakes import template

ADMIN = uuid.UUID(int=1)
OTHER = uuid.UUID(int=2)


def _jpeg(w: int = 800, h: int = 600) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (120, 90, 60)).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        s.add(
            template(
                id=1,
                slug="noir",
                title="Кино-нуар",
                prompt="secret",
                fields=[{"type": "photo", "key": "photo", "label": "Фото", "count": 1}],
            )
        )
        s.add(User(id=ADMIN, email="Boss@example.com"))
        s.add(User(id=OTHER, email="other@example.com"))
        s.commit()
        yield s


@pytest.fixture
def client(session: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(get_settings(), "admin_login", "admin")
    monkeypatch.setattr(get_settings(), "admin_password", SecretStr("s3cret-pass"))
    storage = MemoryStorage()
    store = MemorySessionStore()
    buyer_store = MemorySessionStore()
    app = create_app()
    app.dependency_overrides[get_admin_session_store] = lambda: store
    app.dependency_overrides[get_session_store] = lambda: buyer_store
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_photo_repo] = lambda: SqlPhotoRepo(session)
    c = TestClient(app)
    c.storage = storage  # type: ignore[attr-defined]
    c.buyer_sessions = buyer_store  # type: ignore[attr-defined]
    r = c.post("/api/admin/login", json={"login": "admin", "password": "s3cret-pass"})
    assert r.status_code == 200
    c.headers["X-CSRF-Token"] = c.cookies["vg_csrf"]
    return c


def test_without_login_401(client: TestClient) -> None:
    c = TestClient(client.app)
    for path in (
        "/api/admin/me",
        "/api/admin/products",
        "/api/admin/video-models",
        "/api/admin/templates",
        "/api/admin/studio",
        "/api/admin/summary",
        "/api/admin/users",
        "/api/admin/payments",
        "/api/admin/categories",
        "/api/admin/nalog",
        "/api/admin/products/1/checks",
    ):
        assert c.get(path).status_code == 401
    c.cookies.set("vg_admin", "x" * 43)
    assert c.get("/api/admin/me").status_code == 401
    assert client.get("/api/admin/me").json() == {"admin": True}


def test_wrong_password(client: TestClient) -> None:
    c = TestClient(client.app)
    for login, pw in (("admin", "nope"), ("root", "s3cret-pass"), ("", "")):
        r = c.post("/api/admin/login", json={"login": login, "password": pw})
        assert r.status_code == 401
        assert "vg_admin" not in c.cookies


def test_user_session_is_not_admin(client: TestClient) -> None:
    # Токен покупателя в cookie админки не пускает: у админки своё хранилище.
    c = TestClient(client.app)
    c.cookies.set("vg_session", "y" * 43)
    assert c.get("/api/admin/me").status_code == 401


def test_logout(client: TestClient) -> None:
    assert client.post("/api/admin/logout").status_code == 204
    assert client.get("/api/admin/me").status_code == 401


def test_csrf_required_with_admin_cookie(client: TestClient) -> None:
    del client.headers["X-CSRF-Token"]
    r = client.post("/api/admin/products", json={"slug": "a", "title": "b", "prompt": "c"})
    assert r.status_code == 403


def test_csrf_cookie_restored_after_user_logout(client: TestClient) -> None:
    # Выход покупателя в той же вкладке не стирает CSRF-токен админки.
    assert client.post("/api/auth/logout").status_code == 204
    assert client.cookies.get("vg_csrf")
    # Пропавшая cookie выдаётся заново через GET /api/auth/csrf, существующая не меняется.
    token = client.cookies.get("vg_csrf")
    assert client.get("/api/auth/csrf").status_code == 204
    assert client.cookies.get("vg_csrf") == token
    client.cookies.delete("vg_csrf")
    assert client.get("/api/auth/csrf").status_code == 204
    fresh = client.cookies.get("vg_csrf")
    assert fresh
    assert fresh != token
    client.headers["X-CSRF-Token"] = fresh
    assert client.post("/api/admin/templates", json={}).status_code == 201


def test_empty_password_closes_admin(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "admin_password", SecretStr(""))
    assert client.get("/api/admin/me").status_code == 404
    r = client.post("/api/admin/login", json={"login": "admin", "password": ""})
    assert r.status_code == 404


def _upload(client: TestClient) -> str:
    """Как браузер: форма от API, фото прямо в S3."""
    form = client.post("/api/photos/uploads").json()
    client.storage.put(form["fields"]["key"], _jpeg(), "image/jpeg")  # type: ignore[attr-defined]
    response = client.post("/api/photos", json={"upload_id": form["upload_id"]})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


SNAPSHOT = {
    "template": {
        "slug": "noir",
        "title": "Кино-нуар",
        "description": "Описание",
        "prompt": "p",
        "price_kopecks": 25000,
    },
    "generation": {
        "model": "stub/video",
        "image_mode": "first_frame",
        "resolution": "360p",
    },
    "inputs": {},
    "fields": None,
}


def _run(s: Session) -> TemplateRun:
    r = TemplateRun(
        id=uuid.uuid4(),
        prompt="p",
        duration_s=5,
        provider="scripted",
        model="stub/video",
        resolution="360p",
        status="queued",
        frame_s3_key="sandbox/x/frame.jpg",
        created_at=datetime.now(UTC),
        recipe_snapshot=SNAPSHOT,
    )
    s.add(r)
    s.commit()
    return r


def test_job_id_fits_long_routerai_ids() -> None:
    # Настоящий id задачи Gemini у RouterAI — 71 символ, 64 не хватило на проде.
    from app.infrastructure.persistence.models import OrderVideo

    for model in (OrderVideo, TemplateRun):
        assert model.__table__.c.provider_job_id.type.length >= 128


def test_reporting_empty_payments_and_summary(client: TestClient) -> None:
    response = client.get("/api/admin/summary")
    assert response.status_code == 200
    assert response.json()["users"] == 2
    assert response.json()["revenue_kopecks"] == 0
    assert response.json()["recorded_generation_cost_kopecks"] == 0
    assert client.get("/api/admin/payments").json() == {
        "items": [],
        "total": 0,
        "limit": 50,
        "offset": 0,
    }


def test_summary_period_filter(client: TestClient) -> None:
    for period in ("today", "week", "month", "all"):
        response = client.get("/api/admin/summary", params={"period": period})
        assert response.status_code == 200
        assert response.json()["users"] == 2
    assert client.get("/api/admin/summary", params={"period": "year"}).status_code == 422


def test_summary_period_start() -> None:
    from datetime import UTC, datetime

    from app.application.reporting.queries import period_start

    now = datetime(2026, 11, 25, 22, 30, tzinfo=UTC)  # 01:30 26.11 по Москве
    assert period_start("all", now) is None
    assert period_start("today", now) == datetime(2026, 11, 25, 21, 0, tzinfo=UTC)
    assert (now - period_start("week", now)).days == 7
    assert (now - period_start("month", now)).days == 30


def test_nalog_connection_status_without_credentials(client: TestClient) -> None:
    response = client.get("/api/admin/nalog")
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["status"] == "not_configured"
    assert body["inn_masked"] is None
    assert body["formation"] == {"ready": False, "missing": ["NPD_INN", "NPD_PASSWORD"]}
    assert body["delivery"] == {"ready": False, "missing": ["SMTP_USER", "SMTP_PASSWORD"]}
    dumped = str(body)
    assert "password" not in dumped.lower() or body["formation"]["missing"] == [
        "NPD_INN",
        "NPD_PASSWORD",
    ]
    assert client.post("/api/admin/nalog/connect").status_code == 422
    assert client.post("/api/admin/nalog/connect").json()["detail"] == "nalog_not_configured"


def test_cached_nalog_session_is_not_reported_configured(
    session: Session, client: TestClient
) -> None:
    session.add(
        NalogSession(
            key="default",
            inn="123456789012",
            payload="encrypted-not-a-secret",
            status="connected",
            updated_at=datetime.now(UTC),
        )
    )
    session.commit()
    body = client.get("/api/admin/nalog").json()
    assert body["configured"] is False
    assert body["status"] == "not_configured"
    assert body["inn_masked"] is None
    assert "123456789012" not in str(body)


def test_partial_nalog_or_smtp_shows_only_missing_keys(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "npd_inn", "123456789012")
    monkeypatch.setattr(settings, "npd_password", None)
    monkeypatch.setattr(settings, "smtp_user", "mail@example.com")
    monkeypatch.setattr(settings, "smtp_password", None)
    body = client.get("/api/admin/nalog").json()
    assert body["configured"] is False
    assert body["formation"]["missing"] == ["NPD_PASSWORD"]
    assert body["delivery"]["missing"] == ["SMTP_PASSWORD"]
    assert "123456789012" not in str(body)
    assert "mail@example.com" not in str(body)


def test_user_search_pagination_and_literal_wildcards(client: TestClient) -> None:
    result = client.get("/api/admin/users", params={"search": "BOSS", "limit": 1}).json()
    assert result["total"] == 1
    assert result["items"][0]["email"] == "Boss@example.com"
    assert result["items"][0]["orders"] == 0
    assert client.get("/api/admin/users", params={"search": "%"}).json()["total"] == 0
    assert (
        len(client.get("/api/admin/users", params={"limit": 1, "offset": 1}).json()["items"]) == 1
    )
    assert client.get("/api/admin/users", params={"limit": 101}).status_code == 422
    assert client.get("/api/admin/users", params={"offset": -1}).status_code == 422
    assert client.get("/api/admin/payments", params={"status": "invented"}).status_code == 422


def test_model_catalog_for_local_mode_is_explicit(client: TestClient) -> None:
    response = client.get("/api/admin/video-models")
    assert response.status_code == 200
    catalog = response.json()
    assert catalog["provider"] == "mock"
    ids = {m["id"]: m for m in catalog["models"]}
    assert set(ids) == {"stub/video", "stub/photo"}
    assert ids["stub/video"]["kind"] == "video"
    assert ids["stub/photo"]["kind"] == "photo"


def test_reporting_separates_actual_example_expenses_from_unknown(
    client: TestClient, session: Session
) -> None:
    known, unknown = _run(session), _run(session)
    known.status, known.cost_kopecks = "succeeded", 1234
    unknown.status = "needs_review"
    session.commit()
    payload = client.get("/api/admin/summary").json()
    assert payload["customer_generation_cost_kopecks"] == 0
    assert payload["example_generation_cost_kopecks"] == 1234
    assert payload["recorded_generation_cost_kopecks"] == 1234
    assert payload["examples_without_reported_cost"] == 1


def test_admin_products_list_is_exhaustive_for_client_filters(
    client: TestClient, session: Session
) -> None:
    session.add_all(
        template(id=i, slug=f"template-{i}", title=f"Шаблон {i}", prompt="scene")
        for i in range(2, 208)
    )
    session.commit()
    response = client.get("/api/admin/products")
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 207
    assert {row["id"] for row in rows} == set(range(1, 208))
    assert rows[-1]["title"] == "Шаблон 207"


PHOTO_FIELD = [{"type": "photo", "key": "photo", "label": "Фото", "count": 1}]
SOURCE = "Человек под дождём, {{text}} {{photo1:Фото}}{{duration:10}}"


def _full_template(client: TestClient, **extra: object) -> dict:
    body = {
        "slug": "rain",
        "title": "Дождь",
        "description": "Ролик под дождём",
        "prompt": SOURCE,
        "price_rub": 300,
        "sample_inputs": {"text": "ура"},
        "model": "stub/video",
        "resolution": "720p",
    } | extra
    r = client.post("/api/admin/templates", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_template_saves_incomplete_and_run_requires_full_card(client: TestClient) -> None:
    empty = client.post("/api/admin/templates", json={})
    assert empty.status_code == 201
    template = empty.json()
    assert template["price_rub"] is None
    assert template["generation"]["model"] is None
    assert template["kind"] == "video"
    assert template["contract_error"]
    body = {"photo_inputs": {}, "request_id": str(uuid.uuid4())}
    r = client.post(f"/api/admin/templates/{template['id']}/runs", json=body)
    assert r.status_code == 422
    assert r.json()["detail"] == "slug_required"
    patched = client.patch(f"/api/admin/templates/{template['id']}", json={"title": "Черновик"})
    assert patched.json()["title"] == "Черновик"
    assert (
        client.patch(f"/api/admin/templates/{template['id']}", json={"revision": 2}).status_code
        == 422
    )
    assert client.delete(f"/api/admin/templates/{template['id']}").status_code == 204
    assert client.get("/api/admin/templates").json() == []


def test_template_preview_renders_prompt(client: TestClient) -> None:
    template = _full_template(client)
    r = client.post(f"/api/admin/templates/{template['id']}/preview")
    assert r.status_code == 200, r.text
    assert r.json()["prompt"] == "Человек под дождём, ура the opening frame"


def test_delete_product_keeps_orders(client: TestClient, session: Session) -> None:
    session.add(
        Order(
            id=uuid.uuid4(),
            draft_token_hash="h",
            product_id=1,
            product_title="Кино-нуар",
            product_slug="noir",
            prompt="secret",
            duration_s=10,
            amount_kopecks=25000,
            user_id=ADMIN,
        )
    )
    session.commit()
    assert client.get("/api/admin/products").json()[0]["orders"] == 1
    assert client.delete("/api/admin/products/1").status_code == 204
    order = session.scalars(select(Order)).one()
    assert order.product_id is None
    assert order.product_title == "Кино-нуар"
    assert client.get("/api/admin/products").json() == []


def test_user_orders_survive_product_delete(client: TestClient, session: Session) -> None:
    order_id = uuid.uuid4()
    session.add(
        Order(
            id=order_id,
            draft_token_hash="h",
            product_id=1,
            product_title="Кино-нуар",
            product_slug="noir",
            prompt="secret",
            duration_s=10,
            amount_kopecks=25000,
            user_id=ADMIN,
        )
    )
    session.commit()
    assert client.delete("/api/admin/products/1").status_code == 204
    rows = client.get(f"/api/admin/users/{ADMIN}/orders").json()
    assert rows["total"] == 1
    assert [(r["id"], r["template"], r["amount_kopecks"]) for r in rows["items"]] == [
        (str(order_id), "Кино-нуар", 25000)
    ]
    assert client.get(f"/api/admin/users/{OTHER}/orders").json()["items"] == []
    detail = client.get(f"/api/admin/orders/{order_id}").json()
    assert detail["status"] is None
    assert detail["video_ready"] is False
    assert detail["template"] == "Кино-нуар"
    assert detail["photos"] == []
    assert TestClient(client.app).get(f"/api/admin/users/{ADMIN}/orders").status_code == 401


def test_photo_labels_number_repeated_fields() -> None:
    from app.domain.reporting.projections import photo_labels

    fields = [{"type": "photo", "key": "family", "label": "Семья"}]
    photos = photo_labels(fields, [(0, "family"), (1, "family"), (2, "other")])
    assert [p.label for p in photos] == ["Семья · 1", "Семья · 2", "Фото"]


def test_generation_history_lists_and_serves_customer_video(
    client: TestClient, session: Session
) -> None:
    ready_id = uuid.uuid4()
    queued_id = uuid.uuid4()
    session.add(
        Order(
            id=ready_id,
            draft_token_hash="h1",
            product_id=1,
            product_title="Кино-нуар",
            product_slug="noir",
            prompt="secret",
            duration_s=10,
            amount_kopecks=25000,
            user_id=ADMIN,
        )
    )
    session.add(
        Order(
            id=queued_id,
            draft_token_hash="h2",
            product_id=1,
            product_title="Кино-нуар",
            product_slug="noir",
            prompt="secret",
            duration_s=10,
            amount_kopecks=25000,
            user_id=OTHER,
        )
    )
    session.add(
        OrderVideo(
            order_id=ready_id,
            provider="routerai",
            model="stub/video",
            resolution="720p",
            status="succeeded",
            video_s3_key="results/ready.mp4",
            finished_at=datetime.now(UTC),
        )
    )
    session.add(
        OrderVideo(
            order_id=queued_id,
            provider="routerai",
            model="stub/video",
            resolution="720p",
            status="queued",
        )
    )
    photo_id = uuid.uuid4()
    session.add(
        Photo(
            id=photo_id,
            draft_token_hash="h1",
            s3_key="photos/face.jpg",
            width=800,
            height=600,
            size_bytes=1200,
            status="uploaded",
            created_at=datetime.now(UTC),
            expires_at=datetime.now(UTC),
        )
    )
    session.add(OrderPhoto(order_id=ready_id, position=0, field_key="photo", photo_id=photo_id))
    session.commit()
    client.storage.put("results/ready.mp4", b"video", "video/mp4")  # type: ignore[attr-defined]
    client.storage.put("photos/face.jpg", b"jpeg", "image/jpeg")  # type: ignore[attr-defined]

    rows = client.get("/api/admin/generations").json()
    assert rows["total"] == 2
    by_id = {item["id"]: item for item in rows["items"]}
    assert by_id[str(ready_id)]["email"]
    assert by_id[str(ready_id)]["template"] == "Кино-нуар"
    assert by_id[str(ready_id)]["kind"] == "video"
    assert by_id[str(ready_id)]["status"] == "succeeded"
    assert by_id[str(ready_id)]["video_ready"] is True
    assert by_id[str(queued_id)]["video_ready"] is False
    assert by_id[str(queued_id)]["status"] == "queued"

    only_ready = client.get("/api/admin/generations", params={"status": "succeeded"}).json()
    assert [item["id"] for item in only_ready["items"]] == [str(ready_id)]

    media = client.get(f"/api/admin/orders/{ready_id}/video", follow_redirects=False)
    assert media.status_code in {302, 307}
    assert client.get(f"/api/admin/orders/{queued_id}/video").status_code == 404
    assert TestClient(client.app).get("/api/admin/generations").status_code == 401

    detail = client.get(f"/api/admin/orders/{ready_id}").json()
    assert detail["prompt"] == "secret"
    assert detail["template"] == "Кино-нуар"
    assert detail["video_ready"] is True
    assert detail["photos"] == [{"position": 0, "label": "Фото"}]
    assert "photo_id" not in detail["photos"][0]
    face = client.get(f"/api/admin/orders/{ready_id}/photos/0", follow_redirects=False)
    assert face.status_code in {302, 307}
    assert client.get(f"/api/admin/orders/{ready_id}/photos/1").status_code == 404
    assert client.get(f"/api/admin/orders/{uuid.uuid4()}").status_code == 404

    user_rows = client.get(f"/api/admin/users/{ADMIN}/orders").json()
    assert user_rows["items"][0]["id"] == str(ready_id)
    assert user_rows["items"][0]["kind"] == "video"
    assert user_rows["items"][0]["video_ready"] is True


def test_prompt_contract_builds_client_fields_per_model(client: TestClient) -> None:
    model = "stub/video"
    r = client.post(
        "/api/admin/prompt-contract",
        json={
            "prompt": "{{photo1:Вы}} в {{choice:Где?:Лес=a forest|Море}}, {{text:Имя}}"
            " {{duration:12}}",
            "model": model,
            "resolution": "720p",
        },
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["error"] is None
    assert out["duration_s"] == 12
    assert [f["key"] for f in out["fields"]] == ["photo1", "choice", "text"]
    bad = client.post(
        "/api/admin/prompt-contract",
        json={"prompt": "{{text1}} {{duration:10}}", "model": model, "resolution": "720p"},
    ).json()
    assert bad["error"]
    assert bad["fields"] == []
    other = client.post(
        "/api/admin/prompt-contract", json={"prompt": "{{duration:10}}", "model": "x/unknown"}
    ).json()
    assert other["error"] == "модели нет в каталоге провайдера"
    long = client.post(
        "/api/admin/prompt-contract",
        json={"prompt": "{{duration:40}}", "model": model, "resolution": "720p"},
    ).json()
    assert long["error"]


def test_template_recipe_is_checked_against_catalog(client: TestClient) -> None:
    template = _full_template(client)
    url = f"/api/admin/templates/{template['id']}"
    assert template["contract_error"] is None
    assert client.patch(url, json={"model": "x/unknown"}).json()["contract_error"]
    assert client.patch(url, json={"model": "stub/photo"}).json()["contract_error"]
    assert client.patch(url, json={"model": "stub/video", "resolution": "4K"}).json()[
        "contract_error"
    ]
    silent = client.patch(url, json={"resolution": "720p", "audio": False}).json()
    assert silent["contract_error"] is None
    assert silent["generation"]["audio"] is False
    assert client.patch(url, json={"fields": []}).status_code == 422
    broken = client.patch(url, json={"prompt": "без длительности {{text}}"}).json()
    assert broken["contract_error"]


def test_studio_photo_draft_uses_chosen_photo_model(client: TestClient) -> None:
    r = client.post(
        "/api/admin/templates",
        json={
            "kind": "photo",
            "model": "stub/photo",
            "image_mode": "references",
            "resolution": "2K",
            "prompt": "Ёлочная игрушка с лицом {{photo1:Фото}}",
        },
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["kind"] == "photo"
    assert d["generation"]["model"] == "stub/photo"
    assert d["duration_s"] == 0
    assert d["contract_error"] is None
    bad = client.patch(
        f"/api/admin/templates/{d['id']}", json={"prompt": "{{photo1}} {{duration:10}}"}
    )
    assert bad.json()["contract_error"]


def test_categories_crud_and_product_assignment(client: TestClient) -> None:
    created = client.post(
        "/api/admin/categories",
        json={"name": "Воспоминания", "slug": "memories", "kind": "video", "sort_order": 1},
    )
    assert created.status_code == 201, created.text
    category = created.json()
    assert category["name"] == "Воспоминания"
    assert category["slug"] == "memories"
    assert client.get("/api/admin/categories").json()[0]["id"] == category["id"]
    assert (
        client.patch(
            f"/api/admin/categories/{category['id']}",
            json={"name": "Память"},
        ).json()["name"]
        == "Память"
    )
    taken = client.post(
        "/api/admin/categories",
        json={"name": "Другое", "slug": "memories", "kind": "video", "sort_order": 2},
    )
    assert taken.status_code == 409
    assigned = client.patch(
        "/api/admin/products/1",
        json={"category_id": category["id"]},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["category_id"] == category["id"]
    blocked = client.delete(f"/api/admin/categories/{category['id']}")
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "category_in_use"
    cleared = client.patch("/api/admin/products/1", json={"category_id": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["category_id"] is None
    assert client.delete(f"/api/admin/categories/{category['id']}").status_code == 204
    assert client.get("/api/admin/categories").json() == []


def test_product_cannot_use_category_of_other_kind(client: TestClient) -> None:
    photo = client.post(
        "/api/admin/categories",
        json={"name": "Портреты", "slug": "portrety", "kind": "photo", "sort_order": 0},
    )
    assert photo.status_code == 201, photo.text
    assigned = client.patch("/api/admin/products/1", json={"category_id": photo.json()["id"]})
    assert assigned.status_code == 409
    assert assigned.json()["detail"] == "category_kind_mismatch"


def test_delete_user_removes_orders_photos_sessions(client: TestClient, session: Session) -> None:
    from datetime import timedelta

    order_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    photo_id = uuid.uuid4()
    video_key = "results/other.mp4"
    photo_key = "photos/other.jpg"
    session.add(
        Photo(
            id=photo_id,
            draft_token_hash="draft",
            user_id=OTHER,
            s3_key=photo_key,
            width=800,
            height=600,
            size_bytes=12,
            status="uploaded",
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
    )
    session.add(
        Order(
            id=order_id,
            draft_token_hash="draft",
            product_id=1,
            product_title="Кино-нуар",
            product_slug="noir",
            prompt="secret",
            duration_s=10,
            amount_kopecks=25000,
            user_id=OTHER,
            photo_id=photo_id,
        )
    )
    session.add(
        PaymentAttempt(
            id=payment_id,
            order_id=order_id,
            provider="robokassa",
            idempotence_key="idem-user",
            amount_kopecks=25000,
            status="succeeded",
        )
    )
    session.add(
        OrderVideo(
            order_id=order_id,
            provider="routerai",
            model="stub/video",
            resolution="720p",
            status="succeeded",
            video_s3_key=video_key,
        )
    )
    session.commit()
    client.storage.put(photo_key, b"photo", "image/jpeg")  # type: ignore[attr-defined]
    client.storage.put(video_key, b"video", "video/mp4")  # type: ignore[attr-defined]
    token = client.buyer_sessions.create(OTHER, 3600)  # type: ignore[attr-defined]
    assert client.delete(f"/api/admin/users/{OTHER}").status_code == 204
    assert session.get(User, OTHER) is None
    assert session.get(User, ADMIN) is not None
    assert session.scalars(select(Order)).all() == []
    assert session.scalars(select(PaymentAttempt)).all() == []
    assert session.scalars(select(Photo)).all() == []
    assert client.storage.exists(photo_key) is False  # type: ignore[attr-defined]
    assert client.storage.exists(video_key) is False  # type: ignore[attr-defined]
    assert client.buyer_sessions.get(token) is None  # type: ignore[attr-defined]
    assert client.delete(f"/api/admin/users/{OTHER}").status_code == 404


def test_delete_payment_removes_order_keeps_user(client: TestClient, session: Session) -> None:
    order_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    video_key = "results/admin.mp4"
    session.add(
        Order(
            id=order_id,
            draft_token_hash="draft",
            product_id=1,
            product_title="Кино-нуар",
            product_slug="noir",
            prompt="secret",
            duration_s=10,
            amount_kopecks=25000,
            user_id=ADMIN,
        )
    )
    session.add(
        PaymentAttempt(
            id=payment_id,
            order_id=order_id,
            provider="robokassa",
            idempotence_key="idem-pay",
            amount_kopecks=25000,
            status="succeeded",
        )
    )
    session.add(
        OrderVideo(
            order_id=order_id,
            provider="routerai",
            model="stub/video",
            resolution="720p",
            status="succeeded",
            video_s3_key=video_key,
        )
    )
    session.commit()
    client.storage.put(video_key, b"video", "video/mp4")  # type: ignore[attr-defined]
    got = client.get(f"/api/admin/payments/{payment_id}").json()
    assert got["template"] == "Кино-нуар"
    assert got["email"] == "Boss@example.com"
    assert got["amount_kopecks"] == 25000
    assert client.get(f"/api/admin/payments/{uuid.uuid4()}").status_code == 404
    assert client.delete(f"/api/admin/payments/{payment_id}").status_code == 204
    assert session.get(PaymentAttempt, payment_id) is None
    assert session.get(Order, order_id) is None
    assert session.get(User, ADMIN) is not None
    assert client.storage.exists(video_key) is False  # type: ignore[attr-defined]
    assert client.delete(f"/api/admin/payments/{payment_id}").status_code == 404


def test_delete_failed_run_keeps_template(client: TestClient, session: Session) -> None:
    storage = client.storage  # type: ignore[attr-defined]
    storage.put("sandbox/x/frame.jpg", b"x", "image/jpeg")
    created = client.post("/api/admin/templates", json={"title": "Черновик"})
    assert created.status_code == 201
    template_id = created.json()["id"]
    run = _run(session)
    run.status = "failed"
    run.template_id = template_id
    session.commit()
    assert client.delete(f"/api/admin/studio/runs/{run.id}").status_code == 204
    session.expire_all()
    assert session.get(TemplateRun, run.id) is None
    assert not storage.exists("sandbox/x/frame.jpg")
    ids = [row["id"] for row in client.get("/api/admin/templates").json()]
    assert template_id in ids


def test_cannot_delete_active_run(client: TestClient, session: Session) -> None:
    run = _run(session)
    response = client.delete(f"/api/admin/studio/runs/{run.id}")
    assert response.status_code == 409
    assert response.json()["detail"] == "run_in_progress"
    session.expire_all()
    assert session.get(TemplateRun, run.id) is not None


def test_cannot_delete_run_with_product(client: TestClient, session: Session) -> None:
    run = _run(session)
    run.status = "succeeded"
    run.product_id = 1
    session.commit()
    response = client.delete(f"/api/admin/studio/runs/{run.id}")
    assert response.status_code == 409
    assert response.json()["detail"] == "run_has_product"


def test_delete_missing_run_404(client: TestClient) -> None:
    assert client.delete(f"/api/admin/studio/runs/{uuid.uuid4()}").status_code == 404


def _mp4() -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.mp4"
        executable = shutil.which("ffmpeg")
        assert executable
        subprocess.run(  # noqa: S603
            [
                executable,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=red:s=64x112:d=1",
                "-pix_fmt",
                "yuv420p",
                "-t",
                "1",
                str(path),
            ],
            check=True,
            capture_output=True,
        )
        return path.read_bytes()


def _full_photo_template(client: TestClient, **extra: object) -> dict:
    body = {
        "kind": "photo",
        "model": "stub/photo",
        "image_mode": "references",
        "resolution": "2K",
        "slug": "ornament",
        "title": "Игрушка",
        "description": "Ёлочная игрушка",
        "prompt": "Ёлочная игрушка с лицом {{photo1:Фото}}",
        "price_rub": 90,
    } | extra
    r = client.post("/api/admin/templates", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_publish_uploaded_photo_example(client: TestClient) -> None:
    template = _full_photo_template(client)
    r = client.post(
        f"/api/admin/templates/{template['id']}/example",
        files={"file": ("shot.jpg", _jpeg(), "image/jpeg")},
    )
    assert r.status_code == 201, r.text
    product = r.json()
    assert product["title"] == "Игрушка"
    assert product["slug"] == "ornament"
    assert product["is_active"] is False
    assert product["duration_s"] == 0
    assert product["price_rub"] == 90
    assert product["generation"]["model"] == "stub/photo"
    assert client.get("/api/admin/templates").json() == []
    storage = client.storage  # type: ignore[attr-defined]
    keys = list(storage.objects)
    assert any(k.startswith("examples/") and k.endswith(".jpg") for k in keys)
    assert any(k.startswith("posters/") and k.endswith(".jpg") for k in keys)
    example = client.get(product["example_url"], follow_redirects=False)
    assert example.status_code == 302
    poster = client.get(product["poster_url"], follow_redirects=False)
    assert poster.status_code == 302


def test_publish_example_requires_complete_card(client: TestClient) -> None:
    empty = client.post("/api/admin/templates", json={}).json()
    r = client.post(
        f"/api/admin/templates/{empty['id']}/example",
        files={"file": ("shot.jpg", _jpeg(), "image/jpeg")},
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "slug_required"


def test_publish_example_rejects_wrong_kind(client: TestClient) -> None:
    photo = _full_photo_template(client)
    r = client.post(
        f"/api/admin/templates/{photo['id']}/example",
        files={"file": ("clip.mp4", _mp4(), "video/mp4")},
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "example_not_an_image"
    video = _full_template(client, slug="rain-clip")
    r = client.post(
        f"/api/admin/templates/{video['id']}/example",
        files={"file": ("shot.jpg", _jpeg(), "image/jpeg")},
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "example_not_a_video"
    r = client.post(
        f"/api/admin/templates/{video['id']}/example",
        files={"file": ("clip.mp4", b"not-a-video", "video/mp4")},
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "example_not_a_video"


def test_publish_uploaded_video_example_avoids_slug_clash(client: TestClient) -> None:
    template = _full_template(client, slug="noir")
    r = client.post(
        f"/api/admin/templates/{template['id']}/example",
        files={"file": ("clip.mp4", _mp4(), "video/mp4")},
    )
    assert r.status_code == 201, r.text
    product = r.json()
    assert product["slug"] == "noir-2"
    assert product["is_active"] is False
    assert product["duration_s"] == 10
    assert client.get("/api/admin/templates").json() == []
    storage = client.storage  # type: ignore[attr-defined]
    keys = list(storage.objects)
    assert any(k.startswith("examples/") and k.endswith(".mp4") for k in keys)
    assert any(k.startswith("posters/") and k.endswith(".jpg") for k in keys)


def _ready_photo(session: Session, client: TestClient, draft: str = "d" * 40) -> Photo:
    photo = Photo(
        id=uuid.uuid4(),
        draft_token_hash=token_hash(draft),
        s3_key="photos/check.jpg",
        width=720,
        height=1280,
        size_bytes=1,
        status="checked",
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    session.add(photo)
    session.commit()
    client.cookies.set(DRAFT_COOKIE, draft)
    return photo


def test_product_check_runs_without_payment(client: TestClient, session: Session) -> None:
    template = _full_photo_template(client)
    published = client.post(
        f"/api/admin/templates/{template['id']}/example",
        files={"file": ("shot.jpg", _jpeg(), "image/jpeg")},
    )
    assert published.status_code == 201, published.text
    product = published.json()
    assert product["is_active"] is False
    photo = _ready_photo(session, client)
    key = product["fields"][0]["key"]
    request_id = str(uuid.uuid4())
    body = {"photo_inputs": {key: [str(photo.id)]}, "request_id": request_id}
    created = client.post(f"/api/admin/products/{product['id']}/checks", json=body)
    assert created.status_code == 201, created.text
    check = created.json()
    assert check["id"] == request_id
    assert check["amount_kopecks"] == 0
    assert check["source"] == "admin"
    assert check["order_status"] == "generating"
    assert check["status"] == "queued"
    order = session.get(Order, uuid.UUID(request_id))
    assert order is not None
    assert order.user_id is None
    assert order.paid_at is not None
    attempts = session.scalars(
        select(PaymentAttempt).where(PaymentAttempt.order_id == order.id)
    ).all()
    assert attempts == []
    # Повтор с тем же ключом не создаёт вторую генерацию.
    again = client.post(f"/api/admin/products/{product['id']}/checks", json=body)
    assert again.status_code == 201
    assert again.json()["id"] == request_id
    videos = session.scalars(select(OrderVideo).where(OrderVideo.order_id == order.id)).all()
    assert len(videos) == 1
    # В счётчике заказов товара проверки не видны; на выручку не влияют.
    listed_products = client.get("/api/admin/products").json()
    assert next(item["orders"] for item in listed_products if item["id"] == product["id"]) == 0
    assert client.get("/api/admin/summary").json()["payments_succeeded"] == 0
    assert client.get("/api/admin/summary").json()["revenue_kopecks"] == 0
    listed = client.get(f"/api/admin/products/{product['id']}/checks")
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [request_id]
    # Публичной ссылки у проверки нет; возврата быть не может — платежа нет.
    assert client.get(f"/api/share/{order.share_token}").status_code == 404
    rows = client.get("/api/admin/generations").json()["items"]
    assert any(item["id"] == request_id and item["source"] == "admin" for item in rows)


def test_product_check_unknown_product_404(client: TestClient) -> None:
    r = client.post(
        "/api/admin/products/999/checks",
        json={"photo_inputs": {}, "request_id": str(uuid.uuid4())},
    )
    assert r.status_code == 404


def test_product_check_rejects_missing_photo(client: TestClient) -> None:
    template = _full_photo_template(client, slug="ornament-2")
    published = client.post(
        f"/api/admin/templates/{template['id']}/example",
        files={"file": ("shot.jpg", _jpeg(), "image/jpeg")},
    )
    assert published.status_code == 201, published.text
    product = published.json()
    key = product["fields"][0]["key"]
    r = client.post(
        f"/api/admin/products/{product['id']}/checks",
        json={"photo_inputs": {key: [str(uuid.uuid4())]}, "request_id": str(uuid.uuid4())},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "photo_not_found"


def _publish_photo_product(client: TestClient) -> dict:
    template = _full_photo_template(client)
    r = client.post(
        f"/api/admin/templates/{template['id']}/example",
        files={"file": ("shot.jpg", _jpeg(720, 960), "image/jpeg")},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_carousel_returns_five_separate_jpeg_downloads(client: TestClient) -> None:
    product = _publish_photo_product(client)
    r = client.post(f"/api/admin/products/{product['id']}/carousel")
    assert r.status_code == 200, r.text
    body = r.json()
    assert [s["index"] for s in body["slides"]] == [1, 2, 3, 4, 5]
    for slide in body["slides"]:
        assert slide["url"] == f"/api/admin/products/{product['id']}/carousel/{slide['index']}"
        assert slide["download_url"] == f"{slide['url']}?download=true"
        preview = client.get(slide["url"], follow_redirects=False)
        assert preview.status_code == 302
        assert "download=" not in preview.headers["location"]
        saved = client.get(slide["download_url"], follow_redirects=False)
        assert saved.status_code == 302
        assert f"download={product['slug']}-{slide['index']}.jpg" in saved.headers["location"]
    storage = client.storage  # type: ignore[attr-defined]
    keys = [k for k in storage.objects if "carousel" in k and k.endswith(".jpg")]
    assert len(keys) == 5
    again = client.post(f"/api/admin/products/{product['id']}/carousel")
    assert again.status_code == 200
    assert len([k for k in storage.objects if "carousel" in k]) == 5
    assert client.get(f"/api/admin/products/{product['id']}/carousel.zip").status_code == 404


def test_carousel_missing_slide_and_video_product(client: TestClient) -> None:
    product = _publish_photo_product(client)
    assert client.get(f"/api/admin/products/{product['id']}/carousel/1").status_code == 404
    assert client.get(f"/api/admin/products/{product['id']}/carousel/0").status_code == 404
    client.post(f"/api/admin/products/{product['id']}/carousel")
    assert client.get(f"/api/admin/products/{product['id']}/carousel/6").status_code == 404
    video = _full_template(client, slug="rain-clip")
    published = client.post(
        f"/api/admin/templates/{video['id']}/example",
        files={"file": ("clip.mp4", _mp4(), "video/mp4")},
    )
    assert published.status_code == 201, published.text
    r = client.post(f"/api/admin/products/{published.json()['id']}/carousel")
    assert r.status_code == 422
    assert r.json()["detail"] == "carousel_photo_only"


def test_carousel_requires_admin(client: TestClient) -> None:
    product = _publish_photo_product(client)
    guest = TestClient(client.app)
    assert guest.post(f"/api/admin/products/{product['id']}/carousel").status_code == 401
    assert guest.get(f"/api/admin/products/{product['id']}/carousel/1").status_code == 401
