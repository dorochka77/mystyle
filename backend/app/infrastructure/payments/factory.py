"""Платёжный провайдер из настроек. В продукте он один — ЮKassa; подделки только в тестах."""

from app.domain.payments.provider import (
    PaymentProvider,
    ProviderError,
    ProviderPayment,
    ProviderRefund,
)
from app.infrastructure.config import get_settings
from app.infrastructure.payments.yookassa import YooKassaProvider


class NotConfiguredProvider:
    """ЮKassa не настроена: заказ без оплаты (пробный стенд) работает, любая оплата падает явно."""

    name = "yookassa"
    test_mode = True

    def create(self, **_: object) -> ProviderPayment:
        raise ProviderError("yookassa_not_configured")

    def get(self, payment_id: str) -> ProviderPayment:
        raise ProviderError("yookassa_not_configured")

    def refund(self, **_: object) -> ProviderRefund:
        raise ProviderError("yookassa_not_configured")

    def get_refund(self, refund_id: str) -> ProviderRefund:
        raise ProviderError("yookassa_not_configured")


def make_payment_provider() -> PaymentProvider:
    settings = get_settings()
    if not settings.yookassa_shop_id or not settings.yookassa_secret_key:
        return NotConfiguredProvider()
    return YooKassaProvider(
        shop_id=settings.yookassa_shop_id,
        secret_key=settings.yookassa_secret_key.get_secret_value(),
        public_url=settings.public_url,
        vat_code=settings.yookassa_vat_code,
        tax_system_code=settings.yookassa_tax_system_code,
        payment_mode=settings.yookassa_payment_mode,
        payment_subject=settings.yookassa_payment_subject,
        test_mode=settings.yookassa_test_mode,
    )
