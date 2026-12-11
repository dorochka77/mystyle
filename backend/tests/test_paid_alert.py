import uuid

from app.application.orders.payments import paid_alert
from app.domain.orders.entities import Order


def _order(snapshot: dict | None) -> Order:
    return Order(id=uuid.uuid4(), recipe_snapshot=snapshot)


def test_оплата_разбора_как_раньше() -> None:
    text = paid_alert(_order(None), 19900)
    assert text.startswith("💰 Новый заказ, оплачено 199 ₽")


def test_доплата_видна_в_telegram_с_разбором() -> None:
    parent = str(uuid.uuid4())
    text = paid_alert(_order({"colors": {"parent": parent, "look": "studio_2"}}), 9900)
    assert "Доплата «Образ в других цветах», оплачено 99 ₽" in text
    assert f"К разбору {parent}" in text
