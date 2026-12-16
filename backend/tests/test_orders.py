import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth.deps import current_user_id
from app.api.deps import get_limiter, get_settings
from app.api.orders.routes import get_payment_provider
from app.application.config import AppConfig
from app.domain.payments.provider import ProviderError, ProviderPayment
from app.domain.photos.drafts import DRAFT_COOKIE, token_hash
from app.infrastructure.orders.repository import SqlRepository as SqlOrdersRepository
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import (
    Order,
    PaymentAttempt,
    Photo,
    Product,
    User,
)
from app.infrastructure.persistence.session import Base
from main import create_app
from tests.fakes import FakeProvider, category, notify, template

DRAFT = "d" * 40
USER = uuid.UUID(int=1)
OTHER = uuid.UUID(int=2)


class FlakyProvider(FakeProvider):
    """Пробная платёжка, которая может «упасть по сети» после того, как платёж уже создан."""

    def __init__(self) -> None:
        super().__init__()
        self.fail_after_create = False
        self.fail_get = False
        self.override: ProviderPayment | None = None

    def create(self, **kw: object) -> ProviderPayment:
        p = super().create(**kw)  # type: ignore[arg-type]
        if self.fail_after_create:
            raise ProviderError("timeout")
        return p

    def get(self, payment_id: str) -> ProviderPayment:
        if self.fail_get:
            raise ProviderError("timeout")
        return self.override or super().get(payment_id)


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
                id=1,
                slug="noir",
                title="Кино-нуар",
                prompt="secret",
                price_kopecks=25000,
                category_id=1,
            )
        )
        s.add(User(id=USER, email="me@example.com"))
        s.add(User(id=OTHER, email="other@example.com"))
        s.commit()
        yield s


def add_photo(s: Session, draft: str = DRAFT, expired: bool = False) -> Photo:
    pid = uuid.uuid4()
    delta = timedelta(hours=-1 if expired else 1)
    p = Photo(
        id=pid,
        draft_token_hash=token_hash(draft),
        s3_key=f"photos/{pid}.jpg",
        width=720,
        height=1280,
        size_bytes=1,
        status="checked",
        expires_at=datetime.now(UTC) + delta,
    )
    s.add(p)
    s.commit()
    return p


@pytest.fixture
def env(session: Session) -> tuple[TestClient, FlakyProvider, Session]:
    provider = FlakyProvider()
    app = create_app()
    who["id"] = USER
    app.dependency_overrides[current_user_id] = lambda: who["id"]
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_payment_provider] = lambda: provider
    client = TestClient(app)
    client.cookies.set(DRAFT_COOKIE, DRAFT)
    return client, provider, session


who: dict[str, uuid.UUID | None] = {"id": USER}


def order_body(photo: Photo) -> dict[str, object]:
    return {"photo_inputs": {"photo": [str(photo.id)]}, "product_slug": "noir"}


def pay(client: TestClient, s: Session, order_id: str, action: str) -> None:
    """Покупатель платит (или отменяет) на стороне Robokassa, затем приходит её уведомление."""
    a = s.scalars(
        select(PaymentAttempt).where(PaymentAttempt.order_id == uuid.UUID(order_id))
    ).all()
    pid = a[-1].provider_payment_id
    assert pid
    provider = client.app.dependency_overrides[get_payment_provider]()  # type: ignore[attr-defined]
    p = provider.decide(pid, action == "succeed")
    event = "payment.succeeded" if p.status == "succeeded" else "payment.canceled"
    assert notify(client.app, pid, event) == 200  # type: ignore[arg-type]


def count(s: Session, model: type) -> int:
    return s.scalar(select(func.count()).select_from(model)) or 0


def test_create_order_price_from_server(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    photo = add_photo(s)
    r = client.post("/api/orders", json=order_body(photo) | {"amount_rub": 1, "duration_s": 15})
    assert r.status_code == 422
    assert count(s, Order) == 0
    r = client.post("/api/orders", json=order_body(photo))
    assert r.status_code == 201, r.json()
    body = r.json()
    # Цена и длительность берутся из сценария, а не из запроса.
    assert body["amount_rub"] == 250
    assert body["duration_s"] == 10
    order = s.get(Order, uuid.UUID(body["id"]))
    assert order is not None
    assert order.prompt == "secret"
    assert body["status"] == "awaiting_payment"
    assert body["test_mode"] is True
    assert body["payment"]["status"] == "pending"
    assert body["payment"]["confirmation_url"].startswith("https://yoomoney.test/checkout/fake_")
    assert "prompt" not in r.text
    assert "secret" not in r.text


def test_double_click_reuses_payment(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, provider, s = env
    photo = add_photo(s)
    a = client.post("/api/orders", json=order_body(photo)).json()
    b = client.post("/api/orders", json=order_body(photo)).json()
    assert a["id"] == b["id"]
    assert a["payment"]["confirmation_url"] == b["payment"]["confirmation_url"]
    assert count(s, Order) == 1
    assert count(s, PaymentAttempt) == 1
    assert len(provider.payments) == 1


def test_success_marks_paid(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pay(client, s, o["id"], "succeed")
    got = client.get(f"/api/orders/{o['id']}").json()
    assert got["status"] == "paid"
    assert got["payment"] == {"status": "succeeded", "confirmation_url": None}


def test_cancel_then_retry_makes_new_payment(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, s = env
    photo = add_photo(s)
    o = client.post("/api/orders", json=order_body(photo)).json()
    pay(client, s, o["id"], "cancel")
    got = client.get(f"/api/orders/{o['id']}").json()
    assert got["status"] == "awaiting_payment"
    assert got["payment"]["status"] == "canceled"
    again = client.post("/api/orders", json=order_body(photo)).json()
    assert again["id"] == o["id"]
    assert again["payment"]["confirmation_url"] != o["payment"]["confirmation_url"]
    assert count(s, PaymentAttempt) == 2


def test_decision_is_final(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pay(client, s, o["id"], "succeed")
    pay(client, s, o["id"], "cancel")
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "paid"


def test_timeout_on_create_is_retried_with_same_key(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, s = env
    photo = add_photo(s)
    provider.fail_after_create = True
    r = client.post("/api/orders", json=order_body(photo))
    assert r.status_code == 503
    assert s.scalars(select(PaymentAttempt)).one().status == "unknown"
    provider.fail_after_create = False
    again = client.post("/api/orders", json=order_body(photo)).json()
    assert again["payment"]["status"] == "pending"
    # Платёжка уже создала платёж до обрыва: второй не появился.
    assert len(provider.payments) == 1
    assert count(s, PaymentAttempt) == 1


def test_order_is_paid_only_by_notification(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pid = s.scalars(select(PaymentAttempt)).one().provider_payment_id
    assert pid
    provider.decide(pid, True)
    # Без уведомления чтение заказа ничего не спрашивает у Robokassa и не меняет статус.
    provider.fail_get = True
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "awaiting_payment"
    # Robokassa недоступна при перечитывании: 503, она повторит уведомление.
    assert notify(client.app, pid) == 503  # type: ignore[arg-type]
    provider.fail_get = False
    assert notify(client.app, pid) == 200  # type: ignore[arg-type]
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "paid"


def test_repeated_notification_is_idempotent(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pay(client, s, o["id"], "succeed")
    pid = s.scalars(select(PaymentAttempt)).one().provider_payment_id
    assert pid
    for _ in range(3):
        assert notify(client.app, pid) == 200  # type: ignore[arg-type]
    assert count(s, PaymentAttempt) == 1
    assert s.get(Order, uuid.UUID(o["id"])).status == "paid"  # type: ignore[union-attr]


def test_notification_from_foreign_address_is_rejected(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pid = s.scalars(select(PaymentAttempt)).one().provider_payment_id
    assert pid
    provider.decide(pid, True)
    # Обычный клиент (не адрес Robokassa) — 404 и никаких изменений.
    assert (
        client.post(
            "/api/payments/robokassa/result",
            data={"OutSum": "199.00", "InvId": pid, "SignatureValue": "x", "Shp_attempt": ""},
        ).status_code
        == 404
    )
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "awaiting_payment"


def test_unknown_payment_and_event_are_ignored(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, _ = env
    # Платёж есть у провайдера, но не наш: подтверждаем и ничего не меняем.
    alien = provider.create(
        idempotence_key="alien", amount_kopecks=100, description="x", return_url="/orders/x"
    )
    assert notify(client.app, alien.id) == 200  # type: ignore[arg-type]
    # Провайдер не подтвердил платёж: не ACK-аем, она повторит уведомление.
    assert notify(client.app, "nope") == 503  # type: ignore[arg-type]
    assert notify(client.app, "x", "deal.closed") == 200  # type: ignore[arg-type]


def test_payment_webhook_before_saved_create_response_is_bound(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, s = env
    provider.fail_after_create = True
    o = client.post("/api/orders", json=order_body(add_photo(s)))
    assert o.status_code == 503
    attempt = s.scalars(select(PaymentAttempt)).one()
    assert attempt.provider_payment_id is None
    (payment,) = provider.payments.values()
    provider.decide(payment.id, True)
    assert notify(client.app, payment.id) == 200  # type: ignore[arg-type]
    s.refresh(attempt)
    assert attempt.provider_payment_id == payment.id
    assert attempt.status == "succeeded"


def test_create_response_never_marks_order_paid(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, s = env
    original = provider.create

    def paid_at_once(**kw: object) -> ProviderPayment:
        p = original(**kw)  # type: ignore[arg-type]
        provider.decide(p.id, True)
        return provider.get(p.id)

    provider.create = paid_at_once  # type: ignore[method-assign]
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    assert o["status"] == "awaiting_payment"
    attempt = s.scalars(select(PaymentAttempt)).one()
    assert notify(client.app, attempt.provider_payment_id) == 200  # type: ignore[arg-type]
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "paid"


def test_amount_mismatch_is_not_paid(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pid = s.scalars(select(PaymentAttempt)).one().provider_payment_id
    assert pid
    provider.override = ProviderPayment(pid, "succeeded", 100, None)
    assert notify(client.app, pid) == 200  # type: ignore[arg-type]
    got = client.get(f"/api/orders/{o['id']}").json()
    assert got["status"] == "needs_review"
    assert got["payment"]["status"] == "needs_review"


def test_currency_mismatch_is_not_paid(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pid = s.scalars(select(PaymentAttempt)).one().provider_payment_id
    assert pid
    provider.override = ProviderPayment(pid, "succeeded", 25000, None, currency="USD")
    assert notify(client.app, pid) == 200  # type: ignore[arg-type]
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "needs_review"


def test_foreign_photo_and_order_are_404(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    stranger = add_photo(s, draft="x" * 40)
    assert client.post("/api/orders", json=order_body(stranger)).status_code == 404
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    client.cookies.set(DRAFT_COOKIE, "x" * 40)
    who["id"] = OTHER
    assert client.get(f"/api/orders/{o['id']}").status_code == 404
    client.cookies.clear()
    who["id"] = None
    assert client.get(f"/api/orders/{o['id']}").status_code == 404
    # Свой аккаунт видит заказ и с другого устройства, без cookie черновика.
    who["id"] = USER
    assert client.get(f"/api/orders/{o['id']}").status_code == 200


def test_order_requires_login(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    who["id"] = None
    r = client.post("/api/orders", json=order_body(add_photo(s)))
    assert r.status_code == 401
    assert r.json()["detail"] == "login_required"
    assert count(s, Order) == 0


def test_expired_photo_and_unsold_product(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    assert (
        client.post("/api/orders", json=order_body(add_photo(s, expired=True))).status_code == 404
    )
    noir = s.get(Product, 1)
    assert noir is not None
    noir.is_active = False  # выключенный шаблон не продаётся
    s.commit()
    assert client.post("/api/orders", json=order_body(add_photo(s))).status_code == 404
    s.delete(noir)
    s.commit()
    assert client.post("/api/orders", json=order_body(add_photo(s))).status_code == 404
    body = order_body(add_photo(s)) | {"product_slug": "nope"}
    assert client.post("/api/orders", json=body).status_code == 404


def test_list_orders_only_mine(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    mine = client.post("/api/orders", json=order_body(add_photo(s))).json()
    who["id"] = OTHER
    client.cookies.set(DRAFT_COOKIE, "o" * 40)
    client.post("/api/orders", json=order_body(add_photo(s, "o" * 40)))
    who["id"] = USER
    r = client.get("/api/orders")
    assert r.status_code == 200
    page = r.json()
    assert page["total"] == 1
    assert [i["id"] for i in page["items"]] == [mine["id"]]
    assert page["items"][0]["product_title"] == "Кино-нуар"
    assert page["items"][0]["amount_rub"] == 250
    assert "prompt" not in r.text


def test_list_orders_pages_older_purchases(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    older = uuid.uuid4()
    newer = uuid.uuid4()
    for order_id, title, created in (
        (older, "Старый", datetime(2026, 1, 1, tzinfo=UTC)),
        (newer, "Новый", datetime(2026, 2, 1, tzinfo=UTC)),
    ):
        s.add(
            Order(
                id=order_id,
                draft_token_hash="h",
                product_title=title,
                product_slug="noir",
                prompt="secret",
                duration_s=10,
                amount_kopecks=25000,
                user_id=USER,
                created_at=created,
                share_token=str(order_id),
            )
        )
    s.commit()
    first = client.get("/api/orders", params={"limit": 1, "offset": 0}).json()
    assert first["total"] == 2
    assert first["items"][0]["id"] == str(newer)
    second = client.get("/api/orders", params={"limit": 1, "offset": 1}).json()
    assert second["items"][0]["id"] == str(older)
    assert second["items"][0]["product_title"] == "Старый"


def test_list_orders_requires_login(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, _ = env
    who["id"] = None
    r = client.get("/api/orders")
    assert r.status_code == 401
    assert r.json()["detail"] == "login_required"


def test_video_redirects_owner_to_s3(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    from app.infrastructure.persistence.models import OrderVideo
    from app.infrastructure.photos.s3 import MemoryStorage, get_storage

    client, _, s = env
    storage = MemoryStorage()
    client.app.dependency_overrides[get_storage] = lambda: storage  # type: ignore[attr-defined]
    photo = add_photo(s)
    oid = client.post("/api/orders", json=order_body(photo)).json()["id"]
    url = f"/api/orders/{oid}/video"
    assert client.get(url).status_code == 404  # ещё не готов
    order = s.get(Order, uuid.UUID(oid))
    assert order is not None
    order.status = "fulfilled"
    s.add(
        OrderVideo(
            order_id=order.id,
            provider="mock",
            model="m",
            resolution="720p",
            status="succeeded",
            video_s3_key=f"videos/{oid}.mp4",
        )
    )
    s.commit()
    storage.put(f"videos/{oid}.mp4", b"0123456789", "video/mp4")
    assert client.get(f"/api/orders/{oid}").json()["video_ready"] is True
    r = client.get(url, follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == f"https://s3.test/videos/{oid}.mp4"
    assert r.headers["cache-control"] == "private, no-store"
    d = client.get(url + "?download=true", follow_redirects=False)
    assert d.headers["location"].endswith(f"?download=videograph-{oid}.mp4")
    # Чужой не видит.
    who["id"] = OTHER
    client.cookies.set(DRAFT_COOKIE, "x" * 40)
    assert client.get(url).status_code == 404


def test_razbor_progress_and_images_only_for_paid_owner(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    from app.infrastructure.persistence.models import OrderReport
    from app.infrastructure.photos.s3 import MemoryStorage, get_storage

    client, _, s = env
    storage = MemoryStorage()
    client.app.dependency_overrides[get_storage] = lambda: storage  # type: ignore[attr-defined]
    photo = add_photo(s)
    oid = client.post("/api/orders", json=order_body(photo)).json()["id"]
    url = f"/api/orders/{oid}/razbor"
    order = s.get(Order, uuid.UUID(oid))
    assert order is not None
    s.add(
        OrderReport(
            id=uuid.uuid4(),
            order_id=order.id,
            status="running",
            step="draw",
            images_done=2,
            images_total=7,
            report={"face": "oval"},
            image_keys={"lob": f"orders/{oid}/razbor/lob.jpg"},
            cost_kopecks=0,
        )
    )
    s.commit()
    # До оплаты разбора для клиента не существует.
    assert client.get(url).status_code == 404
    order.paid_at = datetime.now(UTC)
    s.commit()
    body = client.get(url).json()
    assert (body["status"], body["step"]) == ("running", "draw")
    assert (body["images_done"], body["images_total"]) == (2, 7)
    assert body["report"] is None  # текст только по готовности
    assert body["image_variants"] == ["lob"]
    r = client.get(url + "/images/lob", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == f"https://s3.test/orders/{oid}/razbor/lob.jpg"
    assert client.get(url + "/images/missing").status_code == 404
    r = client.get(url + "/images/portrait", follow_redirects=False)
    assert r.headers["location"] == f"https://s3.test/orders/{oid}/razbor/portrait.jpg"
    who["id"] = OTHER
    client.cookies.set(DRAFT_COOKIE, "x" * 40)
    assert client.get(url).status_code == 404
    assert client.get(url + "/images/lob").status_code == 404
    assert client.get(url + "/images/portrait").status_code == 404


def test_razbor_regeneration_is_limited_to_three_per_order(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    from app.infrastructure.persistence.models import OrderReport

    client, _, s = env
    photo = add_photo(s)
    oid = client.post("/api/orders", json=order_body(photo)).json()["id"]
    url = f"/api/orders/{oid}/razbor"
    order = s.get(Order, uuid.UUID(oid))
    assert order is not None
    order.paid_at = datetime.now(UTC)
    report = OrderReport(
        id=uuid.uuid4(),
        order_id=order.id,
        status="running",
        step="draw",
        images_done=2,
        images_total=2,
        report={"face": "oval"},
        image_keys={
            "studio_1": f"orders/{oid}/razbor/studio_1.jpg",
            "studio_2": f"orders/{oid}/razbor/studio_2.jpg",
        },
        cost_kopecks=0,
    )
    s.add(report)
    s.commit()
    # Пока разбор не готов, перерисовывать нечего.
    assert client.post(url + "/images/studio_1/regenerate").status_code == 404
    report.status, report.step, report.finished_at = "succeeded", "done", datetime.now(UTC)
    s.commit()
    body = client.get(url).json()
    assert body["regenerations_left"] == 3
    assert body["regenerating"] == []
    assert body["image_versions"] == {"studio_1": "studio_1", "studio_2": "studio_2"}
    r = client.post(url + "/images/studio_1/regenerate")
    assert (r.status_code, r.json()) == (202, {"regenerations_left": 2})
    # Второе нажатие, пока картинка рисуется, попытку не тратит.
    r = client.post(url + "/images/studio_1/regenerate")
    assert (r.status_code, r.json()["detail"]) == (409, "regen_running")
    body = client.get(url).json()
    assert (body["regenerations_left"], body["regenerating"]) == (2, ["studio_1"])
    assert client.post(url + "/images/portrait/regenerate").status_code == 404
    assert client.post(url + "/images/missing/regenerate").status_code == 404
    assert client.post(url + "/images/studio_2/regenerate").json() == {"regenerations_left": 1}
    s.refresh(report)
    report.regen_queue = None
    s.commit()
    assert client.post(url + "/images/studio_1/regenerate").json() == {"regenerations_left": 0}
    s.refresh(report)
    report.regen_queue = None
    s.commit()
    r = client.post(url + "/images/studio_2/regenerate")
    assert (r.status_code, r.json()["detail"]) == (429, "regen_limit")
    who["id"] = OTHER
    client.cookies.set(DRAFT_COOKIE, "x" * 40)
    assert client.post(url + "/images/studio_2/regenerate").status_code == 404


def test_razbor_colors_upsell_is_own_paid_order_that_queues_the_set(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    from types import SimpleNamespace

    from app.api.deps import get_color_picker
    from app.application.generation.service import enqueue_paid
    from app.infrastructure.generation.repository import SqlRepository as GenerationRepository
    from app.infrastructure.persistence.models import OrderReport

    client, provider, s = env
    options = [
        {"shade": {"id": f"s{i}", "name": f"Оттенок {i}", "hex": "#123456", "level": 5}}
        for i in range(4)
    ]
    client.app.dependency_overrides[get_color_picker] = lambda: lambda r, look, n: options[:n]  # type: ignore[attr-defined]
    photo = add_photo(s)
    oid = client.post("/api/orders", json=order_body(photo)).json()["id"]
    url = f"/api/orders/{oid}/razbor"
    order = s.get(Order, uuid.UUID(oid))
    assert order is not None
    order.paid_at = datetime.now(UTC)
    base_look = {"key": "studio_1", "cut": {"id": "lob"}, "shade": {"id": "own"}}
    report = OrderReport(
        id=uuid.uuid4(),
        order_id=order.id,
        status="succeeded",
        step="done",
        images_done=1,
        images_total=1,
        report={"looks": [base_look]},
        image_keys={"studio_1": f"orders/{oid}/razbor/studio_1.jpg"},
        cost_kopecks=0,
        finished_at=datetime.now(UTC),
    )
    s.add(report)
    s.commit()
    assert client.post(url + "/colors", json={"look": "studio_9"}).status_code == 404
    r = client.post(url + "/colors", json={"look": "studio_1"})
    assert r.status_code == 200
    child = r.json()
    assert (child["amount_rub"], child["product_slug"]) == (99, "razbor-colors")
    assert child["parent_order_id"] == oid
    assert client.get(f"/api/orders/{oid}").json()["parent_order_id"] is None
    listed = {i["id"]: i["parent_order_id"] for i in client.get("/api/orders").json()["items"]}
    assert listed[child["id"]] == oid
    assert child["payment"]["confirmation_url"]
    # Повторное нажатие до оплаты: тот же заказ и тот же платёж.
    assert client.post(url + "/colors", json={"look": "studio_1"}).json()["id"] == child["id"]
    paid = [p for p in provider.payments.values() if p.amount_kopecks == 9900]
    assert len(paid) == 1
    # После оплаты клиент возвращается в свой разбор, в чеке своя услуга.
    assert paid[0].return_url == f"/orders/{oid}"
    assert "в других цветах" in paid[0].description
    body = client.get(url).json()
    assert body["colors_price_rub"] == 99
    [entry] = body["color_sets"]
    assert (entry["look"], entry["status"]) == ("studio_1", "awaiting_payment")
    assert [lk["key"] for lk in entry["looks"]] == [f"studio_1_c{i}" for i in range(1, 5)]
    assert [lk["shade"]["id"] for lk in entry["looks"]] == ["s0", "s1", "s2", "s3"]
    assert all(lk["cut"] == {"id": "lob"} for lk in entry["looks"])
    pay(client, s, child["id"], "succeed")
    enqueue_paid(GenerationRepository(s), SimpleNamespace(video=None))  # type: ignore[arg-type]
    s.expire_all()
    child_order = s.get(Order, uuid.UUID(child["id"]))
    assert child_order is not None
    assert child_order.status == "generating"
    assert client.get(url).json()["color_sets"][0]["status"] == "queued"
    r = client.post(url + "/colors", json={"look": "studio_1"})
    assert (r.status_code, r.json()["detail"]) == (409, "colors_bought")
    who["id"] = OTHER
    client.cookies.set(DRAFT_COOKIE, "x" * 40)
    assert client.post(url + "/colors", json={"look": "studio_1"}).status_code == 404


def test_generic_order_snapshots_rendered_prompt(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, session = env
    product = session.get(Product, 1)
    assert product is not None
    product.prompt = "{date}: «{text}»"
    product.fields = [
        {"type": "photo", "key": "photo", "label": "Фото", "count": 1},
        {"type": "date", "key": "date", "label": "Дата"},
        {"type": "text", "key": "text", "label": "Реплика", "default": "Добрый день!"},
    ]
    session.commit()
    photo = add_photo(session)
    response = client.post("/api/orders", json=order_body(photo))
    assert response.status_code == 422
    assert response.json()["detail"] == "field_required"
    body = order_body(photo) | {"inputs": {"date": "2026-08-01", "text": "ты сука"}}
    assert client.post("/api/orders", json=body).json()["detail"] == "text_rejected"
    assert count(session, Order) == 0
    body["inputs"] = {"date": "2026-08-01", "text": "Привет, Оля!"}
    response = client.post("/api/orders", json=body)
    assert response.status_code == 201
    assert response.json()["details"] == [["Дата", "01.08.2026"], ["Реплика", "Привет, Оля!"]]
    order = session.get(Order, uuid.UUID(response.json()["id"]))
    assert order is not None
    assert order.prompt == "2026-08-01: «Привет, Оля!»"
    assert client.post("/api/orders", json=body).json()["id"] == response.json()["id"]
    body["inputs"] = {"date": "2026-08-01"}
    assert client.post("/api/orders", json=body).json()["id"] != response.json()["id"]


def test_unknown_promo_is_rejected(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    photo = add_photo(s)
    rejected = client.post("/api/orders", json=order_body(photo) | {"promo_code": "FREE"})
    assert rejected.status_code == 422
    assert rejected.json()["detail"] == "promo_invalid"
    assert count(s, Order) == 0
    assert client.post("/api/promo/check", json={"code": "FREE"}).status_code == 422
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/promo/check" in paths
    assert "promo_codes" in Base.metadata.tables
    assert "promo_code" in Order.__table__.columns
    assert "discount_kopecks" not in Order.__table__.columns


def test_expired_unknown_robokassa_attempt_is_not_submitted_again(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, session = env
    provider.fail_after_create = True
    response = client.post("/api/orders", json=order_body(add_photo(session)))
    assert response.status_code == 503
    attempt = session.scalars(select(PaymentAttempt)).one()
    order = session.get(Order, attempt.order_id)
    assert order is not None
    assert attempt.status == "unknown"
    assert attempt.provider_payment_id is None
    attempt.created_at = datetime.now(UTC) - timedelta(hours=23, minutes=1)
    session.commit()
    provider.fail_after_create = False
    again = client.post(f"/api/orders/{order.id}/payment")
    assert again.status_code == 503
    session.refresh(attempt)
    session.refresh(order)
    assert attempt.status == "needs_review"
    assert order.status == "needs_review"
    # Новый POST в Robokassa не ушёл: платёж остался один.
    assert len(provider.payments) == 1


def test_pending_response_never_reverts_succeeded_payment(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    from app.application.orders.payments import _apply

    client, _, session = env
    result = client.post("/api/orders", json=order_body(add_photo(session))).json()
    attempt = session.scalars(select(PaymentAttempt)).one()
    order = session.get(Order, attempt.order_id)
    assert order is not None
    assert attempt.provider_payment_id is not None
    succeeded = ProviderPayment(
        attempt.provider_payment_id, "succeeded", attempt.amount_kopecks, None
    )
    pending = ProviderPayment(attempt.provider_payment_id, "pending", attempt.amount_kopecks, None)
    _apply(SqlOrdersRepository(session), order, attempt, succeeded)
    _apply(SqlOrdersRepository(session), order, attempt, pending)
    assert attempt.status == "succeeded"
    assert order.status == "paid"
    assert str(order.id) == result["id"]


def test_checkout_captures_product_and_model(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, session = env
    product = session.get(Product, 1)
    assert product is not None
    product.generation_config = {"model": "stub/video", "resolution": "720p"}
    session.commit()
    photo = add_photo(session)
    result = client.post("/api/orders", json=order_body(photo))
    assert result.status_code == 201
    order = session.get(Order, uuid.UUID(result.json()["id"]))
    assert order is not None
    assert order.recipe_snapshot is not None
    assert order.recipe_snapshot["generation"] == {
        "image_mode": "first_frame",
        "model": "stub/video",
        "resolution": "720p",
        "reference_video": None,
        "kind": "video",
        "audio": True,
    }
    product.title = "Другое название"
    product.slug = "changed"
    product.prompt = "changed prompt"
    product.generation_config = {"model": "test/changed", "resolution": "360p"}
    session.commit()
    current = client.get(f"/api/orders/{order.id}").json()
    assert current["product_title"] == "Кино-нуар"
    assert current["product_slug"] == "noir"
    assert order.prompt == "secret"
    assert order.recipe_snapshot["generation"] == {
        "image_mode": "first_frame",
        "model": "stub/video",
        "resolution": "720p",
        "reference_video": None,
        "kind": "video",
        "audio": True,
    }
    assert "generation" not in current
    assert "recipe_snapshot" not in current


def test_new_product_price_does_not_reuse_old_payment(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, session = env
    photo = add_photo(session)
    first = client.post("/api/orders", json=order_body(photo)).json()
    product = session.get(Product, 1)
    assert product is not None
    product.price_kopecks = 50000
    session.commit()
    second = client.post("/api/orders", json=order_body(photo)).json()
    assert first["id"] != second["id"]
    assert first["amount_rub"] == 250
    assert second["amount_rub"] == 500


def test_resume_payment_keeps_saved_variables_and_price(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, session = env
    product = session.get(Product, 1)
    assert product is not None
    product.prompt = "Реплика: {text}"
    product.fields = [
        {"type": "photo", "key": "photo", "label": "Фото", "count": 1},
        {"type": "text", "key": "text", "label": "Реплика"},
    ]
    session.commit()
    body = order_body(add_photo(session)) | {
        "inputs": {"text": "Добрый вечер!"},
        "gift": {"sender": "Маша", "message": "Для тебя"},
    }
    response = client.post("/api/orders", json=body)
    order_id = response.json()["id"]
    pay(client, session, order_id, "cancel")
    client.get(f"/api/orders/{order_id}")
    product.prompt, product.fields, product.price_kopecks = "Совсем другая сцена", None, 99000
    product.is_active = False
    session.commit()
    resumed = client.post(f"/api/orders/{order_id}/payment")
    assert resumed.status_code == 200
    assert resumed.json()["id"] == order_id
    assert resumed.json()["amount_rub"] == 250
    assert resumed.json()["gift_from"] == "Маша"
    assert resumed.json()["details"] == [["Реплика", "Добрый вечер!"]]
    assert count(session, Order) == 1
    assert count(session, PaymentAttempt) == 2
    attempts = session.scalars(
        select(PaymentAttempt)
        .where(PaymentAttempt.order_id == uuid.UUID(order_id))
        .order_by(PaymentAttempt.sequence)
    ).all()
    assert [attempt.sequence for attempt in attempts] == [1, 2]
    # Даже совпавшие временные метки и произвольные UUID не меняют порядок попыток.
    attempts[1].created_at = attempts[0].created_at
    session.commit()
    # Повтор кнопки не создаёт ещё одну попытку.
    assert client.post(f"/api/orders/{order_id}/payment").status_code == 200
    assert count(session, PaymentAttempt) == 2
    pay(client, session, order_id, "succeed")
    assert client.post(f"/api/orders/{order_id}/payment").json()["status"] == "paid"
    assert count(session, PaymentAttempt) == 2
    who["id"] = None
    # Тот же браузер продолжает оплату без входа: заказ остаётся у cookie черновика.
    assert client.post(f"/api/orders/{order_id}/payment").status_code == 200
    who["id"] = OTHER
    client.cookies.clear()
    assert client.post(f"/api/orders/{order_id}/payment").status_code == 404


@pytest.mark.parametrize("gift", [False, True])
def test_every_video_has_private_recipient_link_and_real_expiry(
    env: tuple[TestClient, FlakyProvider, Session],
    gift: bool,
) -> None:
    from app.infrastructure.persistence.models import OrderVideo
    from app.infrastructure.photos.s3 import MemoryStorage, get_storage

    client, _, session = env
    storage = MemoryStorage()
    client.app.dependency_overrides[get_storage] = lambda: storage  # type: ignore[attr-defined]
    body = order_body(add_photo(session))
    if gift:
        body["gift"] = {"sender": "Маша", "message": "Для тебя"}
    data = client.post("/api/orders", json=body).json()
    token = data["share_url"].removeprefix("/g/")
    assert len(token) == 32
    shared_url = f"/api/share/{token}"
    assert client.get(shared_url).status_code == 404  # до оплаты ссылки ещё нет
    assert client.get("/api/share/short").status_code == 404
    assert client.get("/api/share/" + "x" * 32).status_code == 404
    order = session.get(Order, uuid.UUID(data["id"]))
    assert order is not None
    order.status = "paid"
    order.paid_at = datetime.now(UTC)
    session.commit()
    # Получатель без аккаунта и без исходного черновика получает только публичную карточку.
    who["id"] = None
    client.cookies.clear()
    card = client.get(shared_url)
    assert card.status_code == 200
    assert card.headers["cache-control"] == "private, no-store"
    assert set(card.json()) == {
        "kind",
        "sender",
        "message",
        "product_title",
        "state",
        "video_expires_at",
        "product_slug",
    }
    assert card.json()["sender"] == ("Маша" if gift else None)
    assert card.json()["state"] == "preparing"
    assert client.get(shared_url + "/video").status_code == 404
    finished = datetime.now(UTC) - timedelta(minutes=1)
    generation = OrderVideo(
        order_id=order.id,
        provider="mock",
        model="m",
        resolution="720p",
        status="succeeded",
        video_s3_key="videos/shared.mp4",
        finished_at=finished,
    )
    session.add(generation)
    order.status = "fulfilled"
    session.commit()
    storage.put("videos/shared.mp4", b"video", "video/mp4")
    card = client.get(shared_url).json()
    assert card["state"] == "ready"
    assert datetime.fromisoformat(card["video_expires_at"]) == finished + timedelta(days=30)
    video = client.get(shared_url + "/video?download=true", follow_redirects=False)
    assert video.status_code == 302
    assert video.headers["location"].endswith("?download=videograph.mp4")
    assert video.headers["referrer-policy"] == "no-referrer"
    # Уборка ещё не запускалась, файл физически есть — доступ всё равно закончился.
    generation.finished_at = datetime.now(UTC) - timedelta(days=30, seconds=1)
    session.commit()
    assert storage.exists("videos/shared.mp4")
    assert client.get(shared_url).json()["state"] == "expired"
    assert client.get(shared_url + "/video", follow_redirects=False).status_code == 404
    who["id"] = USER
    owner = client.get(f"/api/orders/{order.id}").json()
    assert owner["video_ready"] is False
    assert client.get(f"/api/orders/{order.id}/video", follow_redirects=False).status_code == 404


@pytest.mark.parametrize("status", ["failed", "refunding", "refunded"])
def test_shared_failed_order_is_not_forever_preparing(
    env: tuple[TestClient, FlakyProvider, Session],
    status: str,
) -> None:
    client, _, session = env
    data = client.post("/api/orders", json=order_body(add_photo(session))).json()
    order = session.get(Order, uuid.UUID(data["id"]))
    assert order is not None
    order.status = status
    order.paid_at = datetime.now(UTC)
    session.commit()
    who["id"] = None
    client.cookies.clear()
    url = "/api/share/" + order.share_token
    assert client.get(url).json()["state"] == "unavailable"
    assert client.get(url + "/video").status_code == 404


def test_unpaid_review_does_not_expose_recipient_card(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, session = env
    data = client.post("/api/orders", json=order_body(add_photo(session))).json()
    order = session.get(Order, uuid.UUID(data["id"]))
    assert order is not None
    order.status = "needs_review"
    session.commit()
    who["id"] = None
    client.cookies.clear()
    assert client.get("/api/share/" + order.share_token).status_code == 404


def admin_refund(client: TestClient, order_id: str) -> httpx.Response:
    from app.api.admin.routes import require_admin

    client.app.dependency_overrides[require_admin] = lambda: True  # type: ignore[attr-defined]
    try:
        return client.post(
            f"/api/admin/orders/{order_id}/refund", json={"reason": "customer_request"}
        )
    finally:
        client.app.dependency_overrides.pop(require_admin)  # type: ignore[attr-defined]


def test_admin_refund_is_idempotent_and_marks_refunded(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pay(client, s, o["id"], "succeed")
    first = admin_refund(client, o["id"])
    assert first.status_code == 200
    body = first.json()
    assert body["status"] == "succeeded"
    assert body["order_status"] == "refunded"
    assert body["amount_kopecks"] == 25000
    again = admin_refund(client, o["id"])
    assert again.json()["refund_id"] == body["refund_id"]
    # В Robokassa ушёл ровно один возврат.
    assert len(provider.refunds) == 1
    # Повторное уведомление о платеже не возвращает заказ в «оплачен».
    pid = s.scalars(select(PaymentAttempt)).one().provider_payment_id
    assert notify(client.app, pid) == 200  # type: ignore[arg-type]
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "refunded"


def test_refund_requires_admin_and_paid_order(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    r = client.post(f"/api/admin/orders/{o['id']}/refund", json={"reason": "other"})
    assert r.status_code in (401, 403)
    unpaid = admin_refund(client, o["id"])
    assert unpaid.status_code == 409
    assert unpaid.json()["detail"] == "refund_not_allowed"
    assert admin_refund(client, str(uuid.uuid4())).status_code == 404
    assert provider.refunds == {}


def test_pending_refund_is_finished_by_notification(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pay(client, s, o["id"], "succeed")
    original = provider.refund

    def pending_refund(**kw: object):  # type: ignore[no-untyped-def]
        r = original(**kw)  # type: ignore[arg-type]
        provider.set_refund_status(r.id, "pending")
        return provider.refunds[r.id]

    provider.refund = pending_refund  # type: ignore[method-assign]
    body = admin_refund(client, o["id"]).json()
    assert body["status"] == "pending"
    assert body["order_status"] == "refunding"
    refund_id = body["provider_refund_id"]
    provider.set_refund_status(refund_id, "succeeded")
    assert notify(client.app, refund_id, "refund.succeeded") == 200  # type: ignore[arg-type]
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "refunded"


def test_refund_webhook_before_saved_response_is_bound(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    """Robokassa вернула деньги и прислала уведомление, а ответ на наш запрос потерялся."""
    from app.infrastructure.persistence.models import Refund

    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pay(client, s, o["id"], "succeed")
    original = provider.refund
    seen: dict[str, int] = {}

    def refund_then_lose_response(**kw: object):  # type: ignore[no-untyped-def]
        r = original(**kw)  # type: ignore[arg-type]
        # Уведомление пришло раньше, чем мы сохранили ID возврата.
        seen["webhook"] = notify(client.app, r.id, "refund.succeeded")  # type: ignore[arg-type]
        raise ProviderError("timeout")

    provider.refund = refund_then_lose_response  # type: ignore[method-assign]
    r = admin_refund(client, o["id"])
    assert seen["webhook"] == 200
    assert r.status_code == 200
    refund = s.scalars(select(Refund)).one()
    assert refund.status == "succeeded"
    assert refund.provider_refund_id
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "refunded"


def test_late_refund_timeout_does_not_downgrade_success(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    """Повторный запрос ждёт Robokassa, уведомление тем временем фиксирует успех."""
    from app.infrastructure.persistence.models import Refund

    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    pay(client, s, o["id"], "succeed")
    original = provider.refund

    def pending_refund(**kw: object):  # type: ignore[no-untyped-def]
        r = original(**kw)  # type: ignore[arg-type]
        provider.set_refund_status(r.id, "pending")
        return provider.refunds[r.id]

    provider.refund = pending_refund  # type: ignore[method-assign]
    refund_id = admin_refund(client, o["id"]).json()["provider_refund_id"]

    def succeed_then_timeout(**kw: object):  # type: ignore[no-untyped-def]
        provider.set_refund_status(refund_id, "succeeded")
        assert notify(client.app, refund_id, "refund.succeeded") == 200  # type: ignore[arg-type]
        raise ProviderError("timeout")

    provider.refund = succeed_then_timeout  # type: ignore[method-assign]
    again = admin_refund(client, o["id"])
    assert again.status_code == 200
    assert s.scalars(select(Refund)).one().status == "succeeded"
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "refunded"


def test_foreign_refund_notification_is_ignored(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    from app.domain.payments.provider import ProviderRefund

    client, provider, _ = env
    provider.refunds["r_alien"] = ProviderRefund(
        id="r_alien", status="succeeded", payment_id="p_alien", amount_kopecks=100
    )
    assert notify(client.app, "r_alien", "refund.succeeded") == 200  # type: ignore[arg-type]


def test_guest_cannot_create_or_pay_order_as_contract_says(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    who["id"] = None
    r = client.post("/api/orders", json=order_body(add_photo(s)))
    assert r.status_code == 401
    assert r.json()["detail"] == "login_required"
    r = client.post(f"/api/orders/{o['id']}/payment")
    # Видео без входа не создать, но свой браузер может продолжить уже созданную оплату.
    assert r.status_code == 200


def test_lost_webhook_is_reconciled_from_provider(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    from app.application.orders.payments import reconcile_pending

    client, provider, s = env
    o = client.post("/api/orders", json=order_body(add_photo(s))).json()
    attempt = s.scalars(select(PaymentAttempt)).one()
    assert attempt.provider_payment_id
    repo = SqlOrdersRepository(s)
    # Robokassa ещё ждёт оплату — заказ не трогаем.
    assert reconcile_pending(repo, provider) == 1
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "awaiting_payment"
    # Оплата прошла, а уведомление потерялось: сверка проводит заказ.
    provider.decide(attempt.provider_payment_id, True)
    provider.fail_get = True
    assert reconcile_pending(repo, provider) == 0  # Robokassa недоступна — попробуем позже
    provider.fail_get = False
    reconcile_pending(repo, provider)
    assert client.get(f"/api/orders/{o['id']}").json()["status"] == "paid"
    # Оплаченные и старые платежи больше не перечитываем.
    assert repo.pending_payment_ids(datetime.now(UTC) - timedelta(days=1)) == []


def test_razbor_product_order_is_sealed_as_razbor(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, s = env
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
    s.commit()
    body = {"photo_inputs": {"photo": [str(add_photo(s).id)]}, "product_slug": "razbor"}
    r = client.post("/api/orders", json=body)
    assert r.status_code in (200, 201), r.text
    order = s.get(Order, uuid.UUID(r.json()["id"]))
    assert order is not None
    assert order.recipe_snapshot["razbor"] == {"version": 1}
    assert order.amount_kopecks == 19900


WISH_FIELD = {
    "type": "text",
    "key": "wish",
    "label": "Хотите что-то конкретное?",
    "required": False,
    "help_text": "Учтём в одном-двух образах. Можно не заполнять.",
    "placeholder": "Например: каскад, блонд",
    "multiline": False,
    "min_len": 0,
    "max_len": 200,
    "default": "",
}


def test_razbor_order_stores_optional_wish(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, s = env
    s.add(
        template(
            id=2,
            slug="razbor",
            prompt="{wish}",
            title="Разбор лица и стиля",
            price_kopecks=19900,
            duration_s=0,
            category_id=1,
            generation_config={"kind": "video", "model": "razbor/none"},
            example_snapshot={"razbor": {"version": 1}},
            fields=[
                {"type": "photo", "key": "photo", "label": "Ваше фото", "count": 1},
                WISH_FIELD,
            ],
        )
    )
    s.commit()
    photo = str(add_photo(s).id)
    r = client.post(
        "/api/orders",
        json={
            "photo_inputs": {"photo": [photo]},
            "product_slug": "razbor",
            "inputs": {"wish": "каскад, блонд"},
        },
    )
    assert r.status_code in (200, 201), r.text
    order = s.get(Order, uuid.UUID(r.json()["id"]))
    assert order is not None
    assert order.prompt == "каскад, блонд"
    assert order.inputs == [["Хотите что-то конкретное?", "каскад, блонд"]]

    empty = client.post(
        "/api/orders",
        json={"photo_inputs": {"photo": [photo]}, "product_slug": "razbor"},
    )
    assert empty.status_code in (200, 201), empty.text
    blank = s.get(Order, uuid.UUID(empty.json()["id"]))
    assert blank is not None
    assert blank.prompt == ""
    assert blank.inputs is None


class _CountingLimiter:
    def __init__(self) -> None:
        self.hits = 0

    def count(self, key: str, window_s: int) -> int:
        if not key.startswith("free_razbor"):
            return 0
        return self.hits

    def hit(self, key: str, window_s: int) -> int:
        if not key.startswith("free_razbor"):
            return 0
        self.hits += 1
        return self.hits


def _free_env(env: tuple[TestClient, FlakyProvider, Session], per_day: int) -> _CountingLimiter:
    client, _, s = env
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
    s.commit()
    limiter = _CountingLimiter()
    free = AppConfig(free_razbor=True, free_razbor_per_day=per_day)
    client.app.dependency_overrides[get_settings] = lambda: free  # type: ignore[attr-defined]
    client.app.dependency_overrides[get_limiter] = lambda: limiter  # type: ignore[attr-defined]
    return limiter


def test_free_razbor_order_is_paid_without_login_and_payment(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, s = env
    _free_env(env, per_day=5)
    who["id"] = None
    body = {"photo_inputs": {"photo": [str(add_photo(s).id)]}, "product_slug": "razbor"}
    r = client.post("/api/orders", json=body)
    assert r.status_code in (200, 201), r.text
    assert r.json()["status"] == "paid"
    assert r.json()["payment"] is None
    order = s.get(Order, uuid.UUID(r.json()["id"]))
    assert order is not None
    assert order.amount_kopecks == 0
    assert order.recipe_snapshot["razbor"] == {"version": 1}
    # Владелец по cookie черновика видит заказ, чужой нет.
    assert client.get(f"/api/orders/{order.id}").status_code == 200


def test_free_razbor_has_daily_limit(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    limiter = _free_env(env, per_day=1)
    who["id"] = None
    for expected in (201, 429):
        body = {"photo_inputs": {"photo": [str(add_photo(s).id)]}, "product_slug": "razbor"}
        assert client.post("/api/orders", json=body).status_code == expected
    assert limiter.hits == 1


def test_free_razbor_limit_ignores_failed_attempts(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, s = env
    limiter = _free_env(env, per_day=1)
    who["id"] = None
    missing = {"photo_inputs": {"photo": [str(uuid.uuid4())]}, "product_slug": "razbor"}
    assert client.post("/api/orders", json=missing).status_code == 404
    assert limiter.hits == 0
    body = {"photo_inputs": {"photo": [str(add_photo(s).id)]}, "product_slug": "razbor"}
    assert client.post("/api/orders", json=body).status_code == 201
    assert limiter.hits == 1


def test_free_razbor_is_off_by_default(env: tuple[TestClient, FlakyProvider, Session]) -> None:
    client, _, s = env
    who["id"] = None
    s.add(
        template(
            id=2,
            slug="razbor",
            prompt="",
            title="Разбор",
            price_kopecks=19900,
            duration_s=0,
            category_id=1,
            generation_config={"kind": "video", "model": "razbor/none"},
            example_snapshot={"razbor": {"version": 1}},
        )
    )
    s.commit()
    body = {"photo_inputs": {"photo": [str(add_photo(s).id)]}, "product_slug": "razbor"}
    # Без почты гостевой разбор не оформляется, но вход по коду больше не требуется.
    missing = client.post("/api/orders", json=body)
    assert missing.status_code == 422
    assert missing.json()["detail"] == "privacy_required"


def test_paid_notification_kicks_queue_right_away(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    from app.api.deps import get_paid_kick

    client, provider, s = env
    kicks: list[int] = []
    client.app.dependency_overrides[get_paid_kick] = lambda: lambda: kicks.append(1)  # type: ignore[attr-defined]
    client.post("/api/orders", json=order_body(add_photo(s)))
    pid = s.scalars(select(PaymentAttempt)).one().provider_payment_id
    assert pid
    provider.decide(pid, True)
    assert notify(client.app, "nope") == 503  # type: ignore[arg-type]
    assert kicks == []
    assert notify(client.app, pid) == 200  # type: ignore[arg-type]
    assert kicks == [1]


def _add_razbor(s: Session) -> None:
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
    s.commit()


def test_guest_razbor_uses_email_without_code(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _provider, s = env
    _add_razbor(s)
    who["id"] = None
    photo = add_photo(s)
    body = {
        "photo_inputs": {"photo": [str(photo.id)]},
        "product_slug": "razbor",
        "email": "guest@example.com",
        "privacy": True,
        "pd_consent": True,
    }
    r = client.post("/api/orders", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "awaiting_payment"
    assert count(s, PaymentAttempt) == 1
    order = s.get(Order, uuid.UUID(r.json()["id"]))
    assert order is not None
    user = s.scalars(select(User).where(User.email == "guest@example.com")).one()
    assert order.user_id == user.id
    # Тот же браузер видит заказ, хотя он привязан к почте.
    assert client.get(f"/api/orders/{order.id}").status_code == 200
    client.cookies.clear()
    assert client.get(f"/api/orders/{order.id}").status_code == 404


def test_guest_typing_free_email_still_pays(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _provider, s = env
    _add_razbor(s)
    s.add(User(id=uuid.uuid4(), email="free@example.com", free_access=True))
    s.commit()
    who["id"] = None
    r = client.post(
        "/api/orders",
        json={
            "photo_inputs": {"photo": [str(add_photo(s).id)]},
            "product_slug": "razbor",
            "email": "Free@example.com",
            "privacy": True,
            "pd_consent": True,
        },
    )
    # Почта на шаге оплаты не подтверждена: чужой бесплатный доступ так не получить.
    assert r.status_code in (200, 201), r.text
    assert r.json()["status"] == "awaiting_payment"
    assert count(s, PaymentAttempt) == 1


def test_personal_link_opens_paid_razbor_only(
    env: tuple[TestClient, FlakyProvider, Session],
) -> None:
    client, _, s = env
    _add_razbor(s)
    who["id"] = None
    r = client.post(
        "/api/orders",
        json={
            "photo_inputs": {"photo": [str(add_photo(s).id)]},
            "product_slug": "razbor",
            "email": "guest@example.com",
            "privacy": True,
            "pd_consent": True,
        },
    )
    assert r.status_code == 201, r.text
    order = s.get(Order, uuid.UUID(r.json()["id"]))
    assert order is not None
    assert client.get(f"/api/share/{order.share_token}/order").status_code == 404
    pay(client, s, str(order.id), "succeed")
    client.cookies.clear()
    opened = client.get(f"/api/share/{order.share_token}/order")
    assert opened.status_code == 200, opened.text
    assert opened.json()["id"] == str(order.id)
    assert client.get(f"/api/orders/{order.id}").status_code == 200
