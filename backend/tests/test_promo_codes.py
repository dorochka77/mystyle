"""Промокоды разбора и бесплатный доступ, выданный в админке."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth.deps import CSRF_COOKIE, CSRF_HEADER, current_user_id
from app.api.deps import get_payment_provider
from app.domain.photos.drafts import DRAFT_COOKIE
from app.infrastructure.auth.sessions import MemorySessionStore, get_admin_session_store
from app.infrastructure.config import get_settings as get_infra_settings
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import Order, PaymentAttempt, User
from app.infrastructure.persistence.session import Base
from main import create_app
from tests.fakes import FakeProvider, category, template
from tests.test_orders import DRAFT, USER, add_photo


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        s.add(category())
        s.add(
            template(
                id=2,
                slug="razbor",
                prompt="",
                title="Разбор лица и стиля",
                price_kopecks=30000,
                duration_s=0,
                category_id=1,
                generation_config={"kind": "video", "model": "razbor/none"},
                example_snapshot={"razbor": {"version": 1}},
            )
        )
        s.add(User(id=USER, email="me@example.com"))
        s.commit()
        yield s


@pytest.fixture
def client(session: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(get_infra_settings(), "admin_login", "admin")
    monkeypatch.setattr(get_infra_settings(), "admin_password", SecretStr("s3cret-pass"))
    app = create_app()
    app.dependency_overrides[current_user_id] = lambda: USER
    app.dependency_overrides[get_session] = lambda: session
    store = MemorySessionStore()
    app.dependency_overrides[get_admin_session_store] = lambda: store
    app.dependency_overrides[get_payment_provider] = lambda: FakeProvider()
    c = TestClient(app)
    c.cookies.set(DRAFT_COOKIE, DRAFT)
    return c


def admin(client: TestClient) -> None:
    r = client.post("/api/admin/login", json={"login": "admin", "password": "s3cret-pass"})
    assert r.status_code == 200, r.text
    client.headers[CSRF_HEADER] = client.cookies[CSRF_COOKIE]


def order(client: TestClient, session: Session, promo: str | None = None):
    photo = add_photo(session)
    body: dict[str, object] = {
        "photo_inputs": {"photo": [str(photo.id)]},
        "product_slug": "razbor",
    }
    if promo is not None:
        body["promo_code"] = promo
    return client.post("/api/orders", json=body)


def test_without_promo_razbor_costs_full_price(client: TestClient, session: Session) -> None:
    r = order(client, session)
    assert r.status_code == 201, r.text
    assert r.json()["amount_rub"] == 300
    saved = session.get(Order, uuid.UUID(r.json()["id"]))
    assert saved is not None
    assert saved.promo_code is None


def test_promo_sets_price_to_150(client: TestClient, session: Session) -> None:
    admin(client)
    created = client.post(
        "/api/admin/promo-codes", json={"code": "insta", "note": "Threads", "price_rub": 150}
    )
    assert created.status_code == 201, created.text
    assert created.json()["code"] == "INSTA"
    checked = client.post("/api/promo/check", json={"code": " insta "})
    assert checked.status_code == 200, checked.text
    assert checked.json() == {"code": "INSTA", "price_rub": 150, "base_price_rub": 300}
    r = order(client, session, "insta")
    assert r.status_code == 201, r.text
    assert r.json()["amount_rub"] == 150
    saved = session.get(Order, uuid.UUID(r.json()["id"]))
    assert saved is not None
    assert saved.amount_kopecks == 15000
    assert saved.promo_code == "INSTA"


def test_unknown_or_disabled_promo_is_rejected(client: TestClient, session: Session) -> None:
    admin(client)
    created = client.post("/api/admin/promo-codes", json={"code": "OFF1", "price_rub": 150})
    promo_id = created.json()["id"]
    off = client.patch(f"/api/admin/promo-codes/{promo_id}", json={"is_active": False})
    assert off.status_code == 200, off.text
    bad = order(client, session, "OFF1")
    assert bad.status_code == 422
    assert bad.json()["detail"] == "promo_invalid"
    missing = client.post("/api/promo/check", json={"code": "NOPE"})
    assert missing.status_code == 422
    assert session.scalar(select(Order)) is None


def test_reapplying_promo_replaces_unpaid_amount(client: TestClient, session: Session) -> None:
    admin(client)
    client.post("/api/admin/promo-codes", json={"code": "SALE", "price_rub": 150})
    photo = add_photo(session)
    body = {"photo_inputs": {"photo": [str(photo.id)]}, "product_slug": "razbor"}
    first = client.post("/api/orders", json=body)
    assert first.json()["amount_rub"] == 300
    second = client.post("/api/orders", json={**body, "promo_code": "SALE"})
    assert second.status_code == 201, second.text
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["amount_rub"] == 150
    attempts = session.scalars(select(PaymentAttempt).order_by(PaymentAttempt.sequence)).all()
    assert [a.status for a in attempts] == ["canceled", "pending"]
    assert attempts[-1].amount_kopecks == 15000


def test_admin_grants_free_access(client: TestClient, session: Session) -> None:
    admin(client)
    users = client.get("/api/admin/users")
    assert users.status_code == 200, users.text
    assert users.json()["items"][0]["free_access"] is False
    granted = client.patch(
        f"/api/admin/users/{USER}/free-access", json={"free_access": True}
    )
    assert granted.status_code == 200, granted.text
    assert granted.json()["free_access"] is True
    r = order(client, session)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "paid"
    assert r.json()["amount_rub"] == 0
    revoked = client.patch(
        f"/api/admin/users/{USER}/free-access", json={"free_access": False}
    )
    assert revoked.json()["free_access"] is False
