"""Платёжный провайдер из настроек. В продукте он один — Robokassa; подделки только в тестах."""

from app.domain.payments.provider import (
    PaymentProvider,
    ProviderError,
    ProviderPayment,
    ProviderRefund,
)
from app.infrastructure.config import get_settings
from app.infrastructure.payments.robokassa import RobokassaProvider


class NotConfiguredProvider:
    """Robokassa не настроена: заказ без оплаты (пробный стенд) работает, любая оплата падает явно."""

    name = "robokassa"
    test_mode = True

    def create(self, **_: object) -> ProviderPayment:
        raise ProviderError("robokassa_not_configured")

    def get(self, payment_id: str) -> ProviderPayment:
        raise ProviderError("robokassa_not_configured")

    def refund(self, **_: object) -> ProviderRefund:
        raise ProviderError("robokassa_not_configured")

    def get_refund(self, refund_id: str) -> ProviderRefund:
        raise ProviderError("robokassa_not_configured")


def make_payment_provider() -> PaymentProvider:
    settings = get_settings()
    if not settings.robokassa_merchant_login or not settings.robokassa_password1:
        return NotConfiguredProvider()
    if not settings.robokassa_password2:
        return NotConfiguredProvider()
    return RobokassaProvider(
        merchant_login=settings.robokassa_merchant_login,
        password1=settings.robokassa_password1.get_secret_value(),
        password2=settings.robokassa_password2.get_secret_value(),
        password3=(
            settings.robokassa_password3.get_secret_value()
            if settings.robokassa_password3
            else None
        ),
        public_url=settings.public_url,
        hash_algorithm=settings.robokassa_hash,
        test_mode=settings.robokassa_test_mode,
        receipt_tax=settings.robokassa_receipt_tax,
    )
