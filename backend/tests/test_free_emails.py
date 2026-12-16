"""Бесплатный разбор для почт из VG_FREE_EMAILS."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth.deps import current_user_id
from app.api.deps import get_settings
from app.api.orders.routes import get_payment_provider
from app.application.config import AppConfig
from app.domain.photos.drafts import DRAFT_COOKIE
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import NpdReceipt, Order, PaymentAttempt, User
from app.infrastructure.persistence.session import Base
from main import create_app
from tests.fakes import FakeProvider, category, template
from tests.test_orders import DRAFT, USER, add_photo, order_body

FREE = uuid.UUID(int=7)


class CountingProvider(FakeProvider):
    def __init__(self) -> None:
        super().__init__()
        self.created = 0

    def create(self, **kw: object):
        self.created += 1
        return super().create(**kw)  # type: ignore[arg-type]


@pytest.fixture
def env() -> Iterator[tuple[TestClient, CountingProvider, Session]]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        s.add(category())
        s.add(
            template(
                id=1,
                slug="noir",
                title="Кино-нуар",
                prompt="secret",
                price_kopecks=25000,
                category_id=1,
            )
        )
        s.add(
            template(
                id=2,
                slug="razbor",
                prompt="",
                title="Разбор лица и стиля",
                price_kopecks=19900,
                duration_s=0,
                category_id=1,
                generation_config={"kind": "video", "model": "razbor/none"},
                example_snapshot={"razbor": {"version": 1}},
            )
        )
        s.add(User(id=USER, email="me@example.com"))
        s.add(User(id=FREE, email="free@example.com"))
        s.commit()
        provider = CountingProvider()
        app = create_app()
        who = {"id": FREE}
        app.dependency_overrides[current_user_id] = lambda: who["id"]
        app.dependency_overrides[get_session] = lambda: s
        app.dependency_overrides[get_payment_provider] = lambda: provider
        app.dependency_overrides[get_settings] = lambda: AppConfig(
            free_emails="  FREE@Example.com , other-free@example.com"
        )
        client = TestClient(app)
        client.cookies.set(DRAFT_COOKIE, DRAFT)
        client.who = who  # type: ignore[attr-defined]
        yield client, provider, s


def _order(client: TestClient, s: Session):
    photo = add_photo(s)
    return client.post(
        "/api/orders", json={"photo_inputs": {"photo": [str(photo.id)]}, "product_slug": "razbor"}
    ), photo


def _count(s: Session, model: type) -> int:
    return s.scalar(select(func.count()).select_from(model)) or 0


def test_allowlisted_email_gets_razbor_without_payment(env) -> None:
    client, provider, s = env
    r, _ = _order(client, s)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "paid"
    assert r.json()["payment"] is None
    assert r.json()["amount_rub"] == 0
    order = s.get(Order, uuid.UUID(r.json()["id"]))
    assert order is not None
    assert order.amount_kopecks == 0
    assert order.paid_at is not None
    assert order.recipe_snapshot["free"] is True
    assert provider.created == 0
    assert _count(s, PaymentAttempt) == 0
    assert _count(s, NpdReceipt) == 0


def test_allowlist_is_case_insensitive(env) -> None:
    client, _, s = env
    user = s.get(User, FREE)
    assert user is not None
    user.email = "Free@EXAMPLE.com"
    s.commit()
    r, _ = _order(client, s)
    assert r.json()["status"] == "paid"


def test_repeat_click_returns_same_free_order(env) -> None:
    client, _, s = env
    photo = add_photo(s)
    body = {"photo_inputs": {"photo": [str(photo.id)]}, "product_slug": "razbor"}
    first = client.post("/api/orders", json=body)
    second = client.post("/api/orders", json=body)
    assert first.json()["id"] == second.json()["id"]
    assert _count(s, Order) == 1


def test_other_email_pays_as_before(env) -> None:
    client, provider, s = env
    client.who["id"] = USER  # type: ignore[attr-defined]
    r, _ = _order(client, s)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "awaiting_payment"
    assert r.json()["payment"]["confirmation_url"]
    assert provider.created == 1
    order = s.get(Order, uuid.UUID(r.json()["id"]))
    assert order is not None
    assert order.amount_kopecks == 19900


def test_guest_still_needs_login(env) -> None:
    client, _, s = env
    client.who["id"] = None  # type: ignore[attr-defined]
    r, _ = _order(client, s)
    assert r.status_code == 422
    assert r.json()["detail"] == "privacy_required"


def test_empty_allowlist_changes_nothing(env) -> None:
    client, provider, s = env
    client.app.dependency_overrides[get_settings] = lambda: AppConfig()  # type: ignore[attr-defined]
    r, _ = _order(client, s)
    assert r.json()["status"] == "awaiting_payment"
    assert provider.created == 1


def test_resume_unpaid_order_becomes_free(env) -> None:
    client, provider, s = env
    client.app.dependency_overrides[get_settings] = lambda: AppConfig()  # type: ignore[attr-defined]
    r, _ = _order(client, s)
    assert r.json()["status"] == "awaiting_payment"
    client.app.dependency_overrides[get_settings] = lambda: AppConfig(  # type: ignore[attr-defined]
        free_emails="free@example.com"
    )
    again = client.post(f"/api/orders/{r.json()['id']}/payment")
    assert again.status_code == 200, again.text
    assert again.json()["status"] == "paid"
    assert again.json()["payment"] is None
    assert provider.created == 1
    order = s.get(Order, uuid.UUID(r.json()["id"]))
    assert order is not None
    assert order.amount_kopecks == 0
    assert order.recipe_snapshot["free"] is True


def _ready_razbor(client: TestClient, s: Session) -> str:
    """Оплаченный заказ с готовым разбором из одного образа studio_1."""
    from app.api.deps import get_color_picker
    from app.infrastructure.persistence.models import OrderReport

    options = [
        {"shade": {"id": f"s{i}", "name": f"Оттенок {i}", "hex": "#123456", "level": 5}}
        for i in range(4)
    ]
    client.app.dependency_overrides[get_color_picker] = lambda: lambda r, look, n: options[:n]  # type: ignore[attr-defined]
    oid = str(client.post("/api/orders", json=order_body(add_photo(s))).json()["id"])
    order = s.get(Order, uuid.UUID(oid))
    assert order is not None
    order.paid_at = order.paid_at or datetime.now(UTC)
    s.add(
        OrderReport(
            id=uuid.uuid4(),
            order_id=order.id,
            status="succeeded",
            step="done",
            images_done=1,
            images_total=1,
            report={"looks": [{"key": "studio_1", "cut": {"id": "lob"}, "shade": {"id": "own"}}]},
            image_keys={"studio_1": f"orders/{oid}/razbor/studio_1.jpg"},
            cost_kopecks=0,
            finished_at=datetime.now(UTC),
        )
    )
    s.commit()
    return oid


def test_allowlisted_email_gets_colors_upsell_free(env) -> None:
    from types import SimpleNamespace

    from app.application.generation.service import enqueue_paid
    from app.infrastructure.generation.repository import SqlRepository as GenerationRepository

    client, provider, s = env
    oid = _ready_razbor(client, s)
    before = provider.created  # родительский заказ оплачен как обычно
    url = f"/api/orders/{oid}/razbor/colors"
    r = client.post(url, json={"look": "studio_1"})
    assert r.status_code == 200, r.text
    child = r.json()
    assert child["status"] == "paid"
    assert child["payment"] is None
    assert child["amount_rub"] == 0
    assert provider.created == before
    assert _count(s, PaymentAttempt) == before
    assert _count(s, NpdReceipt) == 0
    row = s.get(Order, uuid.UUID(child["id"]))
    assert row is not None
    assert row.recipe_snapshot["free"] is True
    # Повторное нажатие до запуска: тот же заказ.
    assert client.post(url, json={"look": "studio_1"}).json()["id"] == child["id"]
    assert _count(s, Order) == 2
    enqueue_paid(GenerationRepository(s), SimpleNamespace(video=None))  # type: ignore[arg-type]
    s.expire_all()
    assert client.get(f"/api/orders/{oid}/razbor").json()["color_sets"][0]["status"] == "queued"
    again = client.post(url, json={"look": "studio_1"})
    assert (again.status_code, again.json()["detail"]) == (409, "colors_bought")


def test_colors_upsell_stays_paid_for_other_email(env) -> None:
    client, provider, s = env
    client.who["id"] = USER  # type: ignore[attr-defined]
    oid = _ready_razbor(client, s)
    r = client.post(f"/api/orders/{oid}/razbor/colors", json={"look": "studio_1"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "awaiting_payment"
    assert r.json()["amount_rub"] == 99
    assert r.json()["payment"]["confirmation_url"]
    assert provider.created == 2


def test_unpaid_colors_order_becomes_free_on_resume(env) -> None:
    client, provider, s = env
    client.app.dependency_overrides[get_settings] = lambda: AppConfig()  # type: ignore[attr-defined]
    oid = _ready_razbor(client, s)
    url = f"/api/orders/{oid}/razbor/colors"
    child = client.post(url, json={"look": "studio_1"}).json()
    assert child["status"] == "awaiting_payment"
    client.app.dependency_overrides[get_settings] = lambda: AppConfig(  # type: ignore[attr-defined]
        free_emails="free@example.com"
    )
    again = client.post(url, json={"look": "studio_1"})
    assert again.json()["id"] == child["id"]
    assert again.json()["status"] == "paid"
    assert again.json()["payment"] is None
    assert provider.created == 2


def test_guest_order_on_free_email_is_not_made_free_on_resume(env) -> None:
    """Гость ввёл почту из списка: ни заказ, ни повтор оплаты не становятся бесплатными."""
    client, _provider, s = env
    client.who["id"] = None  # type: ignore[attr-defined]
    photo = add_photo(s)
    r = client.post(
        "/api/orders",
        json={
            "photo_inputs": {"photo": [str(photo.id)]},
            "product_slug": "razbor",
            "email": "free@example.com",
            "privacy": True,
            "pd_consent": True,
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "awaiting_payment"
    again = client.post(f"/api/orders/{r.json()['id']}/payment")
    assert again.status_code == 200, again.text
    assert again.json()["status"] == "awaiting_payment"
    # После входа по коду тот же аккаунт получает разбор бесплатно.
    client.who["id"] = FREE  # type: ignore[attr-defined]
    signed = client.post(f"/api/orders/{r.json()['id']}/payment")
    assert signed.json()["status"] == "paid"
