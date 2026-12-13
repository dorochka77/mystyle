"""Партнёрские ссылки блогеров: переход, привязка, только оплаченные, начисления, выплаты."""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth.deps import CSRF_COOKIE, CSRF_HEADER, current_user_id
from app.api.deps import get_payment_provider
from app.application.partners import service
from app.domain.errors import ConflictError, RejectedError
from app.domain.photos.drafts import DRAFT_COOKIE
from app.infrastructure.auth.sessions import MemorySessionStore, get_admin_session_store
from app.infrastructure.config import get_settings as get_infra_settings
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import (
    Order,
    Partner,
    PartnerClick,
    PartnerOrder,
    PaymentAttempt,
    Refund,
    User,
)
from app.infrastructure.persistence.session import Base
from main import create_app
from tests.fakes import FakeProvider, category, notify, template
from tests.test_orders import DRAFT, USER, add_photo

BROWSER = {"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)"}
BOT = {"user-agent": "Googlebot/2.1 (+http://www.google.com/bot.html)"}
FREE_USER = uuid.UUID(int=7)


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
                price_kopecks=19900,
                duration_s=0,
                category_id=1,
                generation_config={"kind": "video", "model": "razbor/none"},
                example_snapshot={"razbor": {"version": 1}},
            )
        )
        s.add(User(id=USER, email="me@example.com"))
        s.add(User(id=FREE_USER, email="free@example.com"))
        s.commit()
        yield s


@pytest.fixture
def client(session: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(get_infra_settings(), "admin_login", "admin")
    monkeypatch.setattr(get_infra_settings(), "admin_password", SecretStr("s3cret-pass"))
    monkeypatch.setattr(get_infra_settings(), "free_emails", "free@example.com")
    app = create_app()
    who = {"id": USER}
    app.dependency_overrides[current_user_id] = lambda: who["id"]
    app.dependency_overrides[get_session] = lambda: session
    store = MemorySessionStore()
    app.dependency_overrides[get_admin_session_store] = lambda: store
    app.dependency_overrides[get_payment_provider] = lambda: FakeProvider()
    c = TestClient(app, headers=BROWSER)
    c.cookies.set(DRAFT_COOKIE, DRAFT)
    c.who = who
    return c


def admin(client: TestClient) -> None:
    r = client.post("/api/admin/login", json={"login": "admin", "password": "s3cret-pass"})
    assert r.status_code == 200
    client.headers[CSRF_HEADER] = client.cookies[CSRF_COOKIE]


def make_partner(session: Session, slug: str = "anya", percent: int = 50) -> Partner:
    return service.create_partner(session, name=f"Блогер {slug}", slug=slug, percent=percent)


def paid_order(
    session: Session,
    partner: Partner,
    *,
    amount: int = 19900,
    slug: str = "razbor",
    free: bool = False,
    status: str = "succeeded",
    percent: int | None = None,
    refunded: bool = False,
    paid_at: datetime | None = None,
) -> Order:
    """Заказ, привязанный к блогеру, с платежом как после уведомления Robokassa."""
    when = paid_at or datetime.now(UTC)
    order = Order(
        id=uuid.uuid4(),
        draft_token_hash="x" * 64,
        user_id=USER,
        product_title="Разбор",
        product_slug=slug,
        duration_s=0,
        prompt="",
        amount_kopecks=amount,
        status="paid" if status == "succeeded" else "awaiting_payment",
        paid_at=when if status == "succeeded" else None,
        recipe_snapshot={"free": True} if free else {},
    )
    session.add(order)
    session.flush()
    attempt = PaymentAttempt(
        id=uuid.uuid4(),
        order_id=order.id,
        provider="fake",
        idempotence_key=uuid.uuid4().hex,
        amount_kopecks=amount,
        status=status,
        updated_at=when,
    )
    session.add(attempt)
    session.add(
        PartnerOrder(
            order_id=order.id,
            partner_id=partner.id,
            percent=partner.percent if percent is None else percent,
        )
    )
    if refunded:
        session.flush()
        session.add(
            Refund(
                order_id=order.id,
                payment_attempt_id=attempt.id,
                idempotence_key=uuid.uuid4().hex,
                amount_kopecks=amount,
                reason="customer_request",
                status="succeeded",
            )
        )
    session.commit()
    return order


def row(session: Session, slug: str = "anya", period: str = "all") -> service.PartnerStats:
    return next(s for s in service.stats(session, period) if s.partner.slug == slug)


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


# Переход по ссылке


def test_click_remembers_partner_and_counts_once_a_day(
    client: TestClient, session: Session
) -> None:
    make_partner(session)
    first = client.post("/api/partners/click", json={"ref": "anya"})
    assert first.status_code == 204
    assert first.cookies[service.REF_COOKIE] == "anya"
    assert "max-age=2592000" in first.headers["set-cookie"].lower()
    assert client.post("/api/partners/click", json={"ref": "anya"}).status_code == 204
    assert count(session, PartnerClick) == 1
    assert row(session).clicks == 1


def test_click_counts_each_visitor_separately(client: TestClient, session: Session) -> None:
    make_partner(session)
    client.post("/api/partners/click", json={"ref": "anya"})
    other = TestClient(client.app, headers=BROWSER)
    other.post("/api/partners/click", json={"ref": "anya"})
    assert row(session).clicks == 2


def test_unknown_slug_is_silent_and_sets_nothing(client: TestClient, session: Session) -> None:
    r = client.post("/api/partners/click", json={"ref": "nobody"})
    assert r.status_code == 204
    assert service.REF_COOKIE not in r.cookies
    assert count(session, PartnerClick) == 0
    assert client.post("/api/partners/click", json={"ref": "Bad Slug!"}).status_code == 204


def test_bots_are_not_counted(client: TestClient, session: Session) -> None:
    make_partner(session)
    r = client.post("/api/partners/click", json={"ref": "anya"}, headers=BOT)
    assert r.status_code == 204
    assert service.REF_COOKIE not in r.cookies
    assert count(session, PartnerClick) == 0


def test_disabled_partner_link_does_nothing_and_does_not_break(
    client: TestClient, session: Session
) -> None:
    partner = make_partner(session)
    service.update_partner(session, partner.id, {"is_active": False})
    r = client.post("/api/partners/click", json={"ref": "anya"})
    assert r.status_code == 204
    assert service.REF_COOKIE not in r.cookies
    assert count(session, PartnerClick) == 0


def test_last_click_wins(client: TestClient, session: Session) -> None:
    make_partner(session, "anya")
    make_partner(session, "vika")
    client.post("/api/partners/click", json={"ref": "anya"})
    client.post("/api/partners/click", json={"ref": "vika"})
    assert client.cookies[service.REF_COOKIE] == "vika"


def test_click_works_for_logged_in_visitor_without_csrf_header(
    client: TestClient, session: Session
) -> None:
    make_partner(session)
    client.cookies.set("vg_session", "s" * 40)
    assert client.post("/api/partners/click", json={"ref": "anya"}).status_code == 204


# Привязка заказа и оплата


def place(client: TestClient, session: Session) -> str:
    photo = add_photo(session)
    r = client.post(
        "/api/orders", json={"photo_inputs": {"photo": [str(photo.id)]}, "product_slug": "razbor"}
    )
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def pay(client: TestClient, session: Session, order_id: str) -> None:
    attempt = session.scalars(
        select(PaymentAttempt).where(PaymentAttempt.order_id == uuid.UUID(order_id))
    ).one()
    assert attempt.provider_payment_id
    provider = client.app.dependency_overrides[get_payment_provider]()  # type: ignore[attr-defined]
    provider.decide(attempt.provider_payment_id, True)
    assert notify(client.app, attempt.provider_payment_id) == 200  # type: ignore[arg-type]


@pytest.fixture
def shared_provider(client: TestClient) -> FakeProvider:
    provider = FakeProvider()
    client.app.dependency_overrides[get_payment_provider] = lambda: provider  # type: ignore[attr-defined]
    return provider


def test_order_from_link_is_counted_only_after_robokassa_confirms(
    client: TestClient, session: Session, shared_provider: FakeProvider
) -> None:
    make_partner(session)
    client.post("/api/partners/click", json={"ref": "anya"})
    order_id = place(client, session)
    assert count(session, PartnerOrder) == 1
    # Заказ создан, но не оплачен: ничего не начислено.
    assert row(session).orders == 0
    assert row(session).accrued_kopecks == 0
    pay(client, session, order_id)
    stats = row(session)
    assert stats.orders == 1
    assert stats.revenue_kopecks == 19900
    assert stats.accrued_kopecks == 9950
    assert stats.balance_kopecks == 9950


def test_canceled_payment_is_not_counted(
    client: TestClient, session: Session, shared_provider: FakeProvider
) -> None:
    make_partner(session)
    client.post("/api/partners/click", json={"ref": "anya"})
    order_id = place(client, session)
    attempt = session.scalars(select(PaymentAttempt)).one()
    assert attempt.provider_payment_id
    shared_provider.decide(attempt.provider_payment_id, False)
    notify(client.app, attempt.provider_payment_id, "payment.canceled")  # type: ignore[arg-type]
    assert order_id
    assert row(session).orders == 0


def test_order_without_ref_is_not_attributed(client: TestClient, session: Session) -> None:
    make_partner(session)
    place(client, session)
    assert count(session, PartnerOrder) == 0


def test_unpaid_order_is_reattributed_by_last_click(client: TestClient, session: Session) -> None:
    anya = make_partner(session, "anya")
    vika = make_partner(session, "vika")
    client.post("/api/partners/click", json={"ref": "anya"})
    photo = add_photo(session)
    body = {"photo_inputs": {"photo": [str(photo.id)]}, "product_slug": "razbor"}
    assert client.post("/api/orders", json=body).status_code == 201
    client.post("/api/partners/click", json={"ref": "vika"})
    assert client.post("/api/orders", json=body).status_code == 201
    link = session.scalars(select(PartnerOrder)).one()
    assert link.partner_id == vika.id
    assert anya.id != vika.id


def test_disabled_partner_gets_no_new_orders_but_keeps_earned(
    client: TestClient, session: Session, shared_provider: FakeProvider
) -> None:
    partner = make_partner(session)
    client.post("/api/partners/click", json={"ref": "anya"})
    paid_order(session, partner)
    service.update_partner(session, partner.id, {"is_active": False})
    place(client, session)
    assert count(session, PartnerOrder) == 1
    assert row(session).accrued_kopecks == 9950


def test_free_allowlisted_order_is_not_attributed(client: TestClient, session: Session) -> None:
    make_partner(session)
    client.who["id"] = FREE_USER
    client.post("/api/partners/click", json={"ref": "anya"})
    r = client.post(
        "/api/orders",
        json={"photo_inputs": {"photo": [str(add_photo(session).id)]}, "product_slug": "razbor"},
    )
    assert r.status_code == 201
    assert r.json()["amount_rub"] == 0
    assert count(session, PartnerOrder) == 0


def test_attribution_failure_never_breaks_the_order(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_partner(session)
    client.post("/api/partners/click", json={"ref": "anya"})

    def boom(*args: object, **kwargs: object) -> bool:
        raise RuntimeError("boom")

    monkeypatch.setattr(service, "attribute_order", boom)
    assert place(client, session)


def test_upsell_other_products_and_admin_orders_are_not_attributed(session: Session) -> None:
    make_partner(session)
    for slug, source in (("razbor-colors", "customer"), ("noir", "customer"), ("razbor", "admin")):
        order = Order(
            id=uuid.uuid4(),
            draft_token_hash="x" * 64,
            product_title="x",
            product_slug=slug,
            duration_s=0,
            prompt="",
            amount_kopecks=9900,
            status="awaiting_payment",
            source=source,
        )
        session.add(order)
        session.commit()
        assert service.attribute_order(session, order.id, "anya") is False
    assert count(session, PartnerOrder) == 0


# Расчёт


def test_only_real_paid_razbor_counts(session: Session) -> None:
    partner = make_partner(session)
    paid_order(session, partner)
    paid_order(session, partner, status="created")
    paid_order(session, partner, free=True, amount=0)
    paid_order(session, partner, free=True)
    paid_order(session, partner, slug="razbor-colors", amount=9900)
    paid_order(session, partner, refunded=True)
    stats = row(session)
    assert stats.orders == 1
    assert stats.revenue_kopecks == 19900
    assert stats.accrued_kopecks == 9950


def test_hundred_razbors_make_half_of_revenue(session: Session) -> None:
    partner = make_partner(session)
    for _ in range(100):
        paid_order(session, partner)
    stats = row(session)
    assert stats.orders == 100
    assert stats.revenue_kopecks == 1_990_000
    assert stats.accrued_kopecks == 995_000
    assert stats.balance_kopecks == 995_000


def test_percent_is_per_partner_and_fixed_on_the_order(session: Session) -> None:
    anya = make_partner(session, "anya", 50)
    vika = make_partner(session, "vika", 30)
    paid_order(session, anya)
    paid_order(session, vika)
    service.update_partner(session, vika.id, {"percent": 10})
    paid_order(session, vika)
    assert row(session, "anya").accrued_kopecks == 9950
    assert row(session, "vika").accrued_kopecks == 5970 + 1990


def test_default_percent_is_fifty(session: Session) -> None:
    created = service.create_partner(session, name="Аня", slug="anya")
    assert created.percent == 50
    assert created.is_active is True


def test_rounding_goes_to_the_nearest_kopeck() -> None:
    assert service.accrual(19900, 50) == 9950
    assert service.accrual(19901, 50) == 9951
    assert service.accrual(19900, 33) == 6567


def test_period_filter_limits_period_numbers_but_not_balance(session: Session) -> None:
    partner = make_partner(session)
    paid_order(session, partner, paid_at=datetime.now(UTC) - timedelta(days=40))
    paid_order(session, partner)
    month = row(session, period="month")
    assert month.orders == 1
    assert month.accrued_kopecks == 9950
    assert month.balance_kopecks == 19900
    assert row(session, period="all").orders == 2


# Выплаты


def test_payouts_reduce_balance_and_keep_history(session: Session) -> None:
    partner = make_partner(session)
    for _ in range(4):
        paid_order(session, partner)
    first = service.add_payout(
        session, partner.id, amount_kopecks=10000, paid_on=date(2026, 12, 13), note="СБП"
    )
    service.add_payout(session, partner.id, amount_kopecks=5000, paid_on=date(2026, 12, 14))
    stats = row(session)
    assert stats.accrued_kopecks == 39800
    assert stats.paid_kopecks == 15000
    assert stats.balance_kopecks == 24800
    history = service.list_payouts(session, partner.id)
    assert [p.amount_kopecks for p in history] == [5000, 10000]
    service.delete_payout(session, partner.id, first.id)
    assert row(session).balance_kopecks == 34800


def test_payout_cannot_exceed_balance_or_be_empty(session: Session) -> None:
    partner = make_partner(session)
    paid_order(session, partner)
    with pytest.raises(ConflictError):
        service.add_payout(session, partner.id, amount_kopecks=9951, paid_on=date(2026, 12, 13))
    with pytest.raises(RejectedError):
        service.add_payout(session, partner.id, amount_kopecks=0, paid_on=date(2026, 12, 13))
    service.add_payout(session, partner.id, amount_kopecks=9950, paid_on=date(2026, 12, 13))
    assert row(session).balance_kopecks == 0


def test_partner_validation(session: Session) -> None:
    make_partner(session)
    with pytest.raises(ConflictError):
        make_partner(session)
    with pytest.raises(RejectedError):
        service.create_partner(session, name="X", slug="Bad Slug")
    with pytest.raises(RejectedError):
        service.create_partner(session, name="X", slug="ok", percent=101)


# Админка


def test_admin_endpoints_need_login(client: TestClient) -> None:
    assert client.get("/api/admin/partners").status_code == 401
    assert client.post("/api/admin/partners", json={"name": "A", "slug": "a"}).status_code == 401
    assert client.get("/api/admin/partners/1/payouts").status_code == 401


def test_admin_full_cycle(client: TestClient, session: Session) -> None:
    admin(client)
    created = client.post(
        "/api/admin/partners", json={"name": "Аня", "slug": "anya", "note": "рилс в январе"}
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    assert created.json()["percent"] == 50
    assert (
        client.post("/api/admin/partners", json={"name": "Аня 2", "slug": "anya"}).status_code
        == 409
    )
    assert (
        client.post("/api/admin/partners", json={"name": "Z", "slug": "Bad Slug"}).status_code
        == 422
    )
    partner = session.get(Partner, pid)
    assert partner is not None
    paid_order(session, partner)
    listed = client.get("/api/admin/partners", params={"period": "all"}).json()
    item = listed["items"][0]
    assert (item["clicks"], item["orders"], item["revenue_kopecks"]) == (0, 1, 19900)
    assert (item["accrued_kopecks"], item["paid_kopecks"], item["balance_kopecks"]) == (
        9950,
        0,
        9950,
    )
    payout = client.post(
        f"/api/admin/partners/{pid}/payouts",
        json={"amount_kopecks": 9950, "paid_on": "2026-12-13", "note": "перевёл"},
    )
    assert payout.status_code == 201, payout.text
    too_much = client.post(
        f"/api/admin/partners/{pid}/payouts", json={"amount_kopecks": 1, "paid_on": "2026-12-13"}
    )
    assert too_much.status_code == 409
    assert too_much.json()["detail"] == "payout_exceeds_balance"
    history = client.get(f"/api/admin/partners/{pid}/payouts").json()
    assert history[0]["amount_kopecks"] == 9950
    assert client.get("/api/admin/partners").json()["items"][0]["balance_kopecks"] == 0
    off = client.patch(f"/api/admin/partners/{pid}", json={"is_active": False, "percent": 40})
    assert off.json()["is_active"] is False
    assert off.json()["percent"] == 40
    assert client.patch("/api/admin/partners/999", json={"is_active": False}).status_code == 404
    gone = client.delete(f"/api/admin/partners/{pid}/payouts/{history[0]['id']}")
    assert gone.status_code == 204
    assert client.get("/api/admin/partners").json()["items"][0]["balance_kopecks"] == 9950
