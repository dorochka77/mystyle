"""Возврат денег за заказ. Запускает только администратор, автоматических правил нет.

Ключ идемпотентности сохраняется до запроса к Robokassa, поэтому повтор того же возврата
(двойной клик, обрыв сети) не отправляет деньги второй раз.
"""

import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from app.application.payments.ports import RefundRepository
from app.domain.errors import ConflictError, NotFoundError, UnavailableError
from app.domain.orders.entities import SOURCE_ADMIN, Order
from app.domain.payments.entities import Refund
from app.domain.payments.provider import PaymentProvider, ProviderError, ProviderRefund

log = logging.getLogger(__name__)

RefundReason = Literal["customer_request", "duplicate", "service_error", "other"]
# Заказ, за который можно вернуть деньги. Пока идёт генерация — нельзя: дождитесь итога.
REFUNDABLE = ("paid", "fulfilled", "failed", "needs_review", "refunding", "refunded")


@dataclass(frozen=True)
class RefundResult:
    order: Order
    refund: Refund


# Итог возврата у Robokassa окончательный: ни поздний ответ, ни таймаут его не понижают.
TERMINAL = ("succeeded", "canceled")


def _apply(order: Order, refund: Refund, observed: ProviderRefund) -> None:
    if refund.provider_refund_id is None:
        refund.provider_refund_id = observed.id
    if refund.status in TERMINAL:
        return
    refund.status = observed.status
    refund.updated_at = datetime.now(UTC)
    if observed.status == "succeeded":
        order.status = "refunded"
    elif observed.status == "pending":
        order.status = "refunding"
    else:
        # Robokassa отказала в возврате: деньги у покупателя не вернулись, нужен разбор.
        order.status = "needs_review"
        from app.infrastructure.alerts import client_email, safe_alert

        safe_alert(
            f"❌ Robokassa отказала в возврате\nЗаказ {order.id}\n"
            f"Клиент: {client_email(order.user_id)}\nКод: refund_{observed.status}"
        )


def _relock(repo: RefundRepository, order_id: uuid.UUID) -> tuple[Order, Refund]:
    """После запроса к Robokassa блокируем и перечитываем: уведомление могло успеть раньше."""
    order = repo.lock_order(order_id)
    refund = repo.refund_for_order(order_id)
    if order is None or refund is None:
        raise NotFoundError("not_found")
    return order, refund


def refund_order(
    repo: RefundRepository,
    provider: PaymentProvider,
    order_id: uuid.UUID,
    reason: RefundReason,
) -> RefundResult:
    """Полный возврат оплаты заказа. Повтор безопасен и возвращает тот же возврат."""
    order = repo.lock_order(order_id)
    if order is None:
        raise NotFoundError("not_found")
    refund = repo.refund_for_order(order.id)
    if refund is not None and refund.status in ("succeeded", "canceled"):
        return RefundResult(order, refund)
    if order.status not in REFUNDABLE or order.source == SOURCE_ADMIN:
        raise ConflictError("refund_not_allowed")
    attempt = repo.succeeded_attempt(order.id)
    if attempt is None or not attempt.provider_payment_id:
        raise ConflictError("refund_not_allowed")
    if refund is None:
        now = datetime.now(UTC)
        refund = repo.add_refund(
            Refund(
                id=uuid.uuid4(),
                order_id=order.id,
                payment_attempt_id=attempt.id,
                idempotence_key=secrets.token_hex(16),
                amount_kopecks=attempt.amount_kopecks,
                reason=reason,
                status="requested",
                created_at=now,
                updated_at=now,
            )
        )
    order.status = "refunding"
    # Ключ сохранён до запроса: при обрыве повторим тем же ключом.
    repo.commit()
    try:
        observed = provider.refund(
            payment_id=attempt.provider_payment_id,
            idempotence_key=refund.idempotence_key,
            amount_kopecks=refund.amount_kopecks,
            description=f"Возврат по заказу {order.id}",
        )
    except ProviderError as e:
        order, refund = _relock(repo, order.id)
        if refund.status in TERMINAL:
            # Пока ждали ответ, уведомление Robokassa уже зафиксировало итог.
            repo.commit()
            return RefundResult(order, refund)
        refund.status = "unknown"
        refund.updated_at = datetime.now(UTC)
        repo.commit()
        log.warning("refund request failed refund=%s", refund.id)
        raise UnavailableError("refund_unavailable") from e
    order, refund = _relock(repo, order.id)
    _apply(order, refund, observed)
    repo.commit()
    return RefundResult(order, refund)


def confirm_refund_from_provider(
    repo: RefundRepository, provider: PaymentProvider, refund_id: str
) -> bool:
    """Уведомление о возврате: состояние читаем у Robokassa. False — возврат не наш.

    Уведомление может прийти раньше, чем сохранён ответ на запрос возврата. Тогда
    связываем его с нашим возвратом по платежу и сумме из ответа самой Robokassa.
    """
    known = repo.refund_by_provider_id(refund_id)
    observed = provider.get_refund(refund_id)
    if known is not None:
        order_id = known.order_id
    else:
        attempt = (
            repo.attempt_by_provider_payment_id(observed.payment_id)
            if observed.payment_id
            else None
        )
        if attempt is None:
            return False
        order_id = attempt.order_id
    order = repo.lock_order(order_id)
    refund = repo.refund_for_order(order_id)
    if order is None or refund is None:
        log.warning("refund notification without local refund refund=%s", refund_id)
        return False
    if refund.provider_refund_id not in (None, observed.id):
        log.error("refund notification for another refund refund=%s", refund_id)
        return False
    if known is None and observed.amount_kopecks != refund.amount_kopecks:
        log.error("refund notification amount mismatch refund=%s", refund_id)
        return False
    _apply(order, refund, observed)
    repo.commit()
    return True
