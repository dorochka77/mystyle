"""Строка о блогере в Telegram-уведомлении об оплате разбора по партнёрской ссылке."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.application.partners import service
from app.infrastructure import alerts
from app.infrastructure.persistence import session as session_module
from app.infrastructure.persistence.models import Order, PartnerOrder, User
from tests.test_orders import USER
from tests.test_partners import make_partner, pay, place

pytest_plugins = ["tests.test_partners"]

SENT: list[str] = []


class _SameSession:
    """Отдать тестовую сессию, не закрывая её."""

    def __init__(self, s: Session) -> None:
        self.s = s

    def __call__(self) -> "_SameSession":
        return self

    def __enter__(self) -> Session:
        return self.s

    def __exit__(self, *args: object) -> None:
        return None


@pytest.fixture(autouse=True)
def captured(session: Session, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    SENT.clear()
    monkeypatch.setattr(alerts, "safe_alert", lambda text, **kw: SENT.append(text))
    monkeypatch.setattr(session_module, "get_sessionmaker", lambda: _SameSession(session))
    user = session.get(User, USER)
    assert user is not None
    user.email = "test@example.com"
    session.commit()
    return SENT


def paid_messages() -> list[str]:
    return [t for t in SENT if t.startswith(("💰", "🎨"))]


def test_paid_razbor_from_partner_link_names_blogger(
    client: TestClient,
    session: Session,
    captured: list[str],
    shared_provider: object,
) -> None:
    make_partner(session)
    client.post("/api/partners/click", json={"ref": "anya"})
    order_id = place(client, session)
    pay(client, session, order_id)
    [text] = paid_messages()
    assert text == (
        f"💰 Новый заказ, оплачено 199 ₽\nЗаказ {order_id}\nКлиент: test@example.com\n"
        "🤝 По ссылке блогера: Блогер anya (anya), ему 50%: 99,50 ₽"
    )


def test_paid_razbor_without_partner_is_unchanged(
    client: TestClient,
    session: Session,
    shared_provider: object,
) -> None:
    make_partner(session)
    order_id = place(client, session)
    pay(client, session, order_id)
    [text] = paid_messages()
    assert text == f"💰 Новый заказ, оплачено 199 ₽\nЗаказ {order_id}\nКлиент: test@example.com"


def test_partner_lookup_failure_keeps_alert_and_payment(
    client: TestClient,
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
    shared_provider: object,
) -> None:
    make_partner(session)
    client.post("/api/partners/click", json={"ref": "anya"})
    order_id = place(client, session)

    def boom() -> object:
        raise RuntimeError("db down")

    monkeypatch.setattr(session_module, "get_sessionmaker", boom)
    pay(client, session, order_id)
    [text] = paid_messages()
    assert text == f"💰 Новый заказ, оплачено 199 ₽\nЗаказ {order_id}\nКлиент: не удалось узнать"
    order = session.get(Order, uuid.UUID(order_id))
    assert order is not None
    assert order.paid_at is not None


def _linked(session: Session, slug: str, snapshot: dict[str, object]) -> Order:
    partner = make_partner(session, slug="olya")
    order = Order(
        id=uuid.uuid4(),
        draft_token_hash="x" * 64,
        user_id=USER,
        product_title="x",
        product_slug=slug,
        duration_s=0,
        prompt="",
        amount_kopecks=9900,
        status="paid",
        recipe_snapshot=snapshot,
    )
    session.add(order)
    session.flush()
    session.add(PartnerOrder(order_id=order.id, partner_id=partner.id, percent=50))
    session.commit()
    return order


def test_upsell_has_no_blogger_line(session: Session) -> None:
    order = _linked(session, "razbor-colors", {"colors": {"parent": str(uuid.uuid4())}})
    assert service.alert_line(order, 9900) == ""


def test_free_order_has_no_blogger_line(session: Session) -> None:
    order = _linked(session, "razbor", {"free": True})
    assert service.alert_line(order, 19900) == ""


def test_fixed_percent_and_rounding_in_line(session: Session) -> None:
    order = _linked(session, "razbor", {})
    link = session.query(PartnerOrder).filter_by(order_id=order.id).one()
    link.percent = 30
    session.commit()
    assert service.alert_line(order, 19900) == (
        "\n🤝 По ссылке блогера: Блогер olya (olya), ему 30%: 59,70 ₽"
    )
