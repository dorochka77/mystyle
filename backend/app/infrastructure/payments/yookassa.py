"""Адаптер официального API ЮKassa v3: платежи и возвраты.

Тело уведомления не является доказательством оплаты: состояние, сумма, валюта и магазин
читаются отдельным GET с ключом нашего магазина.
"""

from decimal import Decimal, InvalidOperation
from typing import Literal
from urllib.parse import quote, urlsplit

import httpx
from pydantic import BaseModel, Field, StrictBool, ValidationError

from app.domain.payments.provider import ProviderError, ProviderPayment, ProviderRefund


class _Amount(BaseModel):
    value: str = Field(pattern=r"^\d+(?:\.\d{1,2})?$")
    currency: str = Field(min_length=3, max_length=3)


class _Recipient(BaseModel):
    account_id: str


class _Confirmation(BaseModel):
    confirmation_url: str | None = None


class _Payment(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    metadata: dict[str, str] | None = None
    status: Literal["pending", "waiting_for_capture", "succeeded", "canceled"]
    amount: _Amount
    paid: StrictBool
    test: StrictBool
    confirmation: _Confirmation | None = None
    recipient: _Recipient


class _Refund(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    payment_id: str = Field(min_length=1, max_length=64)
    status: Literal["pending", "succeeded", "canceled"]
    amount: _Amount


def _kopecks(amount: _Amount) -> int:
    try:
        value = Decimal(amount.value) * 100
        if not value.is_finite() or value != value.to_integral_value() or value <= 0:
            raise ProviderError("invalid_amount")
        return int(value)
    except (InvalidOperation, ValueError, OverflowError) as exc:
        raise ProviderError("invalid_amount") from exc


def _money(kopecks: int) -> dict[str, str]:
    # Только целочисленные копейки, без ошибок float и значений от клиента.
    return {"value": f"{kopecks // 100}.{kopecks % 100:02d}", "currency": "RUB"}


class YooKassaProvider:
    name = "yookassa"

    def __init__(
        self,
        *,
        shop_id: str,
        secret_key: str,
        public_url: str,
        vat_code: int | None = None,
        payment_mode: str | None = None,
        payment_subject: str | None = None,
        tax_system_code: int | None = None,
        test_mode: bool = True,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._shop_id = shop_id
        self._auth = httpx.BasicAuth(shop_id, secret_key)
        self._public_url = public_url.rstrip("/")
        self._vat_code = vat_code
        self._payment_mode = payment_mode
        self._payment_subject = payment_subject
        self._tax_system_code = tax_system_code
        self.test_mode = test_mode
        self._transport = transport

    def _call(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, object] | None = None,
        key: str | None = None,
    ) -> object:
        # Адрес провайдера фиксирован, редиректы и произвольные адреса не разрешены.
        try:
            with httpx.Client(
                base_url="https://api.yookassa.ru/v3/",
                auth=self._auth,
                transport=self._transport,
                timeout=15,
                follow_redirects=False,
            ) as client:
                response = client.request(
                    method, path, json=body, headers={"Idempotence-Key": key} if key else {}
                )
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Не протаскиваем ответ, персональные данные и Basic Auth в логи/клиент.
            raise ProviderError("yookassa_unavailable") from exc

    def _payment(self, raw: object) -> ProviderPayment:
        try:
            payment = _Payment.model_validate(raw)
        except ValidationError as exc:
            raise ProviderError("yookassa_invalid_payment") from exc
        if payment.test != self.test_mode:
            raise ProviderError("payment_mode_mismatch")
        if payment.recipient.account_id != self._shop_id:
            raise ProviderError("payment_shop_mismatch")
        if payment.status == "succeeded" and not payment.paid:
            raise ProviderError("payment_not_paid")
        confirmation = payment.confirmation.confirmation_url if payment.confirmation else None
        if confirmation and urlsplit(confirmation).scheme != "https":
            raise ProviderError("invalid_confirmation_url")
        return ProviderPayment(
            id=payment.id,
            status="pending" if payment.status == "waiting_for_capture" else payment.status,
            amount_kopecks=_kopecks(payment.amount),
            confirmation_url=confirmation,
            currency=payment.amount.currency,
            attempt_id=(payment.metadata or {}).get("attempt_id", "")[:64],
        )

    @staticmethod
    def _refund(raw: object) -> ProviderRefund:
        try:
            refund = _Refund.model_validate(raw)
        except ValidationError as exc:
            raise ProviderError("yookassa_invalid_refund") from exc
        return ProviderRefund(
            id=refund.id,
            status=refund.status,
            payment_id=refund.payment_id,
            amount_kopecks=_kopecks(refund.amount),
        )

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
        if not customer_email or not 1 <= len(idempotence_key) <= 64 or amount_kopecks <= 0:
            raise ProviderError("invalid_payment_request")
        if not return_url.startswith("/orders/") or "?" in return_url or "#" in return_url:
            raise ProviderError("invalid_return_url")
        amount = _money(amount_kopecks)
        body: dict[str, object] = {
            "amount": amount,
            "capture": True,
            "description": description[:128],
            "confirmation": {"type": "redirect", "return_url": self._public_url + return_url},
        }
        if attempt_id:
            body["metadata"] = {"attempt_id": attempt_id}
        if self._vat_code is not None:
            receipt: dict[str, object] = {
                "customer": {"email": customer_email},
                "items": [
                    {
                        "description": description[:128],
                        "quantity": "1.00",
                        "amount": amount,
                        "vat_code": self._vat_code,
                        "payment_mode": self._payment_mode,
                        "payment_subject": self._payment_subject,
                    }
                ],
            }
            if self._tax_system_code is not None:
                receipt["tax_system_code"] = self._tax_system_code
            body["receipt"] = receipt
        result = self._payment(self._call("POST", "payments", key=idempotence_key, body=body))
        if result.amount_kopecks != amount_kopecks:
            raise ProviderError("payment_amount_mismatch")
        return result

    def get(self, payment_id: str) -> ProviderPayment:
        if not payment_id or len(payment_id) > 64:
            raise ProviderError("invalid_payment_id")
        payment = self._payment(self._call("GET", "payments/" + quote(payment_id, safe="")))
        if payment.id != payment_id:
            raise ProviderError("payment_id_mismatch")
        return payment

    def refund(
        self, *, payment_id: str, idempotence_key: str, amount_kopecks: int, description: str
    ) -> ProviderRefund:
        if not payment_id or not 1 <= len(idempotence_key) <= 64 or amount_kopecks <= 0:
            raise ProviderError("invalid_refund_request")
        body: dict[str, object] = {
            "payment_id": payment_id,
            "amount": _money(amount_kopecks),
            "description": description[:250],
        }
        refund = self._refund(self._call("POST", "refunds", key=idempotence_key, body=body))
        if refund.payment_id != payment_id or refund.amount_kopecks != amount_kopecks:
            raise ProviderError("refund_mismatch")
        return refund

    def get_refund(self, refund_id: str) -> ProviderRefund:
        if not refund_id or len(refund_id) > 64:
            raise ProviderError("invalid_refund_id")
        refund = self._refund(self._call("GET", "refunds/" + quote(refund_id, safe="")))
        if refund.id != refund_id:
            raise ProviderError("refund_id_mismatch")
        return refund
