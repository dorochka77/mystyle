"""Порт платёжного провайдера: платёж, его чтение и возврат."""

from dataclasses import dataclass
from typing import Literal, Protocol

PaymentStatus = Literal["pending", "succeeded", "canceled"]
RefundStatus = Literal["pending", "succeeded", "canceled"]


class ProviderError(Exception):
    """Платёжка не ответила или ответила ошибкой. Результат запроса неизвестен."""


@dataclass(frozen=True)
class ProviderPayment:
    id: str
    status: PaymentStatus
    amount_kopecks: int
    confirmation_url: str | None
    currency: str = "RUB"
    # Наша попытка оплаты, записанная в платёж при создании: по ней уведомление
    # связывается с заказом, даже если ответ на создание платежа потерялся.
    attempt_id: str = ""


@dataclass(frozen=True)
class ProviderRefund:
    id: str
    status: RefundStatus
    payment_id: str = ""
    amount_kopecks: int = 0


class PaymentProvider(Protocol):
    name: str
    test_mode: bool

    def create(
        self,
        *,
        idempotence_key: str,
        amount_kopecks: int,
        description: str,
        return_url: str,
        customer_email: str | None = None,
        attempt_id: str = "",
    ) -> ProviderPayment:
        """Повтор с тем же ключом возвращает тот же платёж, второй не создаётся."""
        ...

    def get(self, payment_id: str) -> ProviderPayment:
        """Текущее состояние платежа у провайдера. Платёж чужого магазина — ProviderError."""
        ...

    def refund(
        self, *, payment_id: str, idempotence_key: str, amount_kopecks: int, description: str
    ) -> ProviderRefund:
        """Повтор с тем же ключом возвращает тот же возврат, деньги второй раз не уходят."""
        ...

    def get_refund(self, refund_id: str) -> ProviderRefund: ...
