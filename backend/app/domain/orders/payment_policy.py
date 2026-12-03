"""Pure confirmed-payment transitions. Transaction locks and I/O belong to the use case."""

from datetime import datetime

from app.domain.orders.entities import Order
from app.domain.payments.entities import PaymentAttempt
from app.domain.payments.provider import ProviderPayment

# Цены и оплата только в рублях.
ORDER_CURRENCY = "RUB"


def apply_payment(order: Order, attempt: PaymentAttempt, p: ProviderPayment, now: datetime) -> bool:
    """Применить состояние платежа у провайдера. True — сумма или валюта не сходятся.

    Повтор того же состояния ничего не меняет: оплата и запуск генерации не удваиваются.
    """
    attempt.provider_payment_id = p.id
    if p.confirmation_url:
        attempt.confirmation_url = p.confirmation_url
    if p.status == "succeeded":
        if p.amount_kopecks != attempt.amount_kopecks or p.currency != ORDER_CURRENCY:
            # Сумма или валюта не сходятся: заказ не отдаём, разбираемся руками.
            attempt.status = "needs_review"
            if order.status == "awaiting_payment":
                order.status = "needs_review"
        elif attempt.status != "succeeded":
            attempt.status = "succeeded"
            if order.status == "awaiting_payment":
                order.status = "paid"
                order.paid_at = now
    elif p.status == "canceled" and attempt.status != "succeeded":
        attempt.status = "canceled"
    elif p.status == "pending" and attempt.status in ("created", "unknown"):
        attempt.status = "pending"
    return p.status == "succeeded" and (
        p.amount_kopecks != attempt.amount_kopecks or p.currency != ORDER_CURRENCY
    )
