"""Pure domain transitions do not need a database, session, HTTP client or ORM instance."""

from datetime import UTC, datetime

from app.domain.orders.entities import Order
from app.domain.orders.payment_policy import apply_payment
from app.domain.payments.entities import PaymentAttempt
from app.domain.payments.provider import ProviderPayment


def test_confirmed_payment_cannot_be_reversed_by_a_late_pending_observation() -> None:
    order = Order(status="awaiting_payment", paid_at=None)
    attempt = PaymentAttempt(status="pending", amount_kopecks=25000)
    now = datetime.now(UTC)
    assert not apply_payment(order, attempt, ProviderPayment("p1", "succeeded", 25000, None), now)
    assert (order.status, attempt.status, order.paid_at) == ("paid", "succeeded", now)
    assert not apply_payment(order, attempt, ProviderPayment("p1", "pending", 25000, None), now)
    assert (order.status, attempt.status, order.paid_at) == ("paid", "succeeded", now)
