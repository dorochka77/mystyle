"""Адаптер Robokassa: ссылка на оплату, ResultURL и OpStateExt.

Оплата подтверждается ResultURL (подпись Пароль#2) и, в боевом режиме, перечитыванием
через OpStateExt. Ответ на create лишь сохраняет InvId и URL. Тестовый OpStateExt
не работает — в test_mode статус для confirm берём из проверенного ResultURL.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Literal
from urllib.parse import quote, urlencode
from xml.etree import ElementTree

import httpx

from app.domain.payments.provider import ProviderError, ProviderPayment, ProviderRefund

PAY_URL = "https://auth.robokassa.ru/Merchant/Index.aspx"
OPSTATE_URL = "https://auth.robokassa.ru/Merchant/WebService/Service.asmx/OpStateExt"
REFUND_CREATE_URL = "https://services.robokassa.ru/RefundService/Refund/Create"
REFUND_STATE_URL = "https://services.robokassa.ru/RefundService/Refund/GetState"

HashName = Literal["md5", "sha1", "sha256", "sha512"]
ReceiptTax = Literal[
    "none",
    "vat0",
    "vat5",
    "vat7",
    "vat10",
    "vat20",
    "vat22",
]

_STATE_PAID = 100
_STATE_PENDING = {5, 50, 60, 80}
_STATE_CANCELED = {10, 20}


def inv_id_from_attempt(attempt_id: str) -> int:
    """Стабильный InvId из UUID попытки: 1 … 2^63-1."""
    try:
        value = uuid.UUID(attempt_id).int % (2**63 - 1)
    except ValueError as exc:
        raise ProviderError("invalid_attempt_id") from exc
    return value or 1


def _money(kopecks: int) -> str:
    if kopecks <= 0:
        raise ProviderError("invalid_amount")
    return f"{kopecks // 100}.{kopecks % 100:02d}"


def _kopecks_from_out_sum(raw: str) -> int:
    try:
        value = Decimal(raw) * 100
        if not value.is_finite() or value != value.to_integral_value() or value <= 0:
            raise ProviderError("invalid_amount")
        return int(value)
    except (InvalidOperation, ValueError, OverflowError) as exc:
        raise ProviderError("invalid_amount") from exc


def _digest(algorithm: HashName, payload: str) -> str:
    return hashlib.new(algorithm, payload.encode("utf-8")).hexdigest()


class RobokassaProvider:
    name = "robokassa"

    def __init__(
        self,
        *,
        merchant_login: str,
        password1: str,
        password2: str,
        public_url: str,
        password3: str | None = None,
        hash_algorithm: HashName = "md5",
        test_mode: bool = True,
        receipt_tax: ReceiptTax = "none",
        description_default: str = "Разбор лица и стиля My Face Style",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not merchant_login or not password1 or not password2:
            raise ProviderError("robokassa_not_configured")
        self._login = merchant_login
        self._password1 = password1
        self._password2 = password2
        self._password3 = password3
        self._public_url = public_url.rstrip("/")
        self._hash = hash_algorithm
        self.test_mode = test_mode
        self._receipt_tax = receipt_tax
        self._description_default = description_default[:128]
        self._transport = transport

    def _sign_payment(
        self,
        *,
        out_sum: str,
        inv_id: int,
        attempt_id: str,
        receipt: str | None,
        success_url: str | None = None,
        fail_url: str | None = None,
    ) -> str:
        parts = [self._login, out_sum, str(inv_id)]
        if receipt:
            # Robokassa: в подпись входит URL-кодированный JSON чека.
            parts.append(receipt)
        if success_url:
            # Официальный SDK Robokassa кладёт SuccessUrl2 и FailUrl2 в подпись как есть,
            # без URL-кодирования. Кодируется только параметр в query ссылки.
            parts.append(success_url)
            parts.append("GET")
        if fail_url:
            parts.append(fail_url)
            parts.append("GET")
        parts.append(self._password1)
        parts.append(f"Shp_attempt={attempt_id}")
        return _digest(self._hash, ":".join(parts))

    def result_signature_ok(
        self,
        *,
        out_sum: str,
        inv_id: str,
        signature: str,
        shp_attempt: str,
    ) -> bool:
        base = f"{out_sum}:{inv_id}:{self._password2}:Shp_attempt={shp_attempt}"
        expected = _digest(self._hash, base)
        return hmac.compare_digest(expected.lower(), signature.lower())

    def payment_from_result(
        self,
        *,
        out_sum: str,
        inv_id: str,
        shp_attempt: str,
    ) -> ProviderPayment:
        return ProviderPayment(
            id=str(int(inv_id)),
            status="succeeded",
            amount_kopecks=_kopecks_from_out_sum(out_sum),
            confirmation_url=None,
            attempt_id=shp_attempt[:64],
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
        if not attempt_id:
            raise ProviderError("invalid_attempt_id")
        if not return_url.startswith("/orders/") or "?" in return_url or "#" in return_url:
            raise ProviderError("invalid_return_url")
        inv_id = inv_id_from_attempt(attempt_id)
        out_sum = _money(amount_kopecks)
        receipt_json = json.dumps(
            {
                "items": [
                    {
                        "name": (description or self._description_default)[:128],
                        "quantity": 1,
                        "sum": float(out_sum),
                        "tax": self._receipt_tax,
                        "payment_method": "full_payment",
                        "payment_object": "service",
                    }
                ]
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        receipt_encoded = quote(receipt_json, safe="")
        success = f"{self._public_url}{return_url}"
        fail = f"{self._public_url}{return_url}"
        signature = self._sign_payment(
            out_sum=out_sum,
            inv_id=inv_id,
            attempt_id=attempt_id,
            receipt=receipt_encoded,
            success_url=success,
            fail_url=fail,
        )
        params: dict[str, str] = {
            "MerchantLogin": self._login,
            "OutSum": out_sum,
            "InvId": str(inv_id),
            "Description": (description or self._description_default)[:100],
            "SignatureValue": signature,
            "Email": customer_email,
            "Culture": "ru",
            "Encoding": "utf-8",
            "Receipt": receipt_encoded,
            "Shp_attempt": attempt_id,
            "SuccessUrl2": success,
            "SuccessUrl2Method": "GET",
            "FailUrl2": fail,
            "FailUrl2Method": "GET",
        }
        if self.test_mode:
            params["IsTest"] = "1"
        url = f"{PAY_URL}?{urlencode(params)}"
        return ProviderPayment(
            id=str(inv_id),
            status="pending",
            amount_kopecks=amount_kopecks,
            confirmation_url=url,
            attempt_id=attempt_id,
        )

    def get(self, payment_id: str) -> ProviderPayment:
        if not payment_id or not re.fullmatch(r"[1-9]\d{0,18}", payment_id):
            raise ProviderError("invalid_payment_id")
        if self.test_mode:
            # OpStateExt не обслуживает тест — сверка только через ResultURL.
            raise ProviderError("robokassa_opstate_unavailable_in_test")
        signature = _digest(self._hash, f"{self._login}:{payment_id}:{self._password2}")
        try:
            with httpx.Client(
                transport=self._transport, timeout=15, follow_redirects=False
            ) as client:
                response = client.get(
                    OPSTATE_URL,
                    params={
                        "MerchantLogin": self._login,
                        "InvoiceID": payment_id,
                        "Signature": signature,
                    },
                )
                response.raise_for_status()
                text = response.text
        except httpx.HTTPError as exc:
            raise ProviderError("robokassa_unavailable") from exc
        return self._parse_opstate(payment_id, text)

    def _parse_opstate(self, payment_id: str, xml_text: str) -> ProviderPayment:
        try:
            root = ElementTree.fromstring(xml_text)  # noqa: S314 ответ Robokassa по HTTPS
        except ElementTree.ParseError as exc:
            raise ProviderError("robokassa_invalid_payment") from exc
        ns = {"r": "http://merchant.roboxchange.com/WebService/"}
        result_code = root.findtext("r:Result/r:Code", namespaces=ns)
        if result_code is None:
            result_code = root.findtext("Result/Code")
        if result_code != "0":
            if result_code == "3":
                raise ProviderError("robokassa_payment_not_found")
            raise ProviderError("robokassa_opstate_error")
        state_code_raw = root.findtext("r:State/r:Code", namespaces=ns) or root.findtext(
            "State/Code"
        )
        try:
            state_code = int(state_code_raw or "-1")
        except ValueError as exc:
            raise ProviderError("robokassa_invalid_payment") from exc
        out_sum = root.findtext("r:Info/r:OutSum", namespaces=ns) or root.findtext("Info/OutSum")
        amount = _kopecks_from_out_sum(out_sum) if out_sum else 0
        attempt = ""
        for field in root.findall("r:UserFields/r:Field", namespaces=ns) or root.findall(
            "UserFields/Field"
        ):
            name = field.findtext("r:Name", namespaces=ns) or field.findtext("Name")
            value = field.findtext("r:Value", namespaces=ns) or field.findtext("Value")
            if name == "Shp_attempt" or name == "attempt":
                attempt = (value or "")[:64]
        if state_code == _STATE_PAID:
            status: Literal["pending", "succeeded", "canceled"] = "succeeded"
        elif state_code in _STATE_CANCELED:
            status = "canceled"
        elif state_code in _STATE_PENDING:
            status = "pending"
        else:
            status = "pending"
        return ProviderPayment(
            id=payment_id,
            status=status,
            amount_kopecks=amount,
            confirmation_url=None,
            attempt_id=attempt,
        )

    def refund(
        self, *, payment_id: str, idempotence_key: str, amount_kopecks: int, description: str
    ) -> ProviderRefund:
        if not self._password3:
            raise ProviderError("robokassa_refunds_not_configured")
        if not payment_id or not 1 <= len(idempotence_key) <= 64 or amount_kopecks <= 0:
            raise ProviderError("invalid_refund_request")
        # Для возврата нужен OpKey из OpStateExt — в test_mode API недоступен.
        if self.test_mode:
            raise ProviderError("robokassa_refunds_unavailable_in_test")
        observed = self.get(payment_id)
        if observed.status != "succeeded":
            raise ProviderError("robokassa_refund_payment_not_paid")
        op_key = self._op_key(payment_id)
        token = self._refund_jwt(
            op_key=op_key, amount_kopecks=amount_kopecks, description=description
        )
        try:
            with httpx.Client(
                transport=self._transport, timeout=15, follow_redirects=False
            ) as client:
                response = client.post(
                    REFUND_CREATE_URL,
                    content=token,
                    headers={"Content-Type": "application/json"},
                )
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError("robokassa_unavailable") from exc
        if not body.get("success") or not body.get("requestId"):
            raise ProviderError("robokassa_refund_rejected")
        return ProviderRefund(
            id=str(body["requestId"]),
            status="pending",
            payment_id=payment_id,
            amount_kopecks=amount_kopecks,
        )

    def get_refund(self, refund_id: str) -> ProviderRefund:
        if not refund_id or len(refund_id) > 64:
            raise ProviderError("invalid_refund_id")
        try:
            with httpx.Client(
                transport=self._transport, timeout=15, follow_redirects=False
            ) as client:
                response = client.get(REFUND_STATE_URL, params={"id": refund_id})
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError("robokassa_unavailable") from exc
        label = str(body.get("label") or "")
        amount = body.get("amount")
        try:
            kopecks = int(Decimal(str(amount)) * 100) if amount is not None else 0
        except (InvalidOperation, ValueError, OverflowError) as exc:
            raise ProviderError("invalid_amount") from exc
        status: Literal["pending", "succeeded", "canceled"]
        if label == "finished":
            status = "succeeded"
        elif label in {"rejected", "failed"}:
            status = "canceled"
        else:
            status = "pending"
        return ProviderRefund(id=refund_id, status=status, amount_kopecks=kopecks)

    def _op_key(self, payment_id: str) -> str:
        signature = _digest(self._hash, f"{self._login}:{payment_id}:{self._password2}")
        try:
            with httpx.Client(
                transport=self._transport, timeout=15, follow_redirects=False
            ) as client:
                response = client.get(
                    OPSTATE_URL,
                    params={
                        "MerchantLogin": self._login,
                        "InvoiceID": payment_id,
                        "Signature": signature,
                    },
                )
                response.raise_for_status()
                text = response.text
        except httpx.HTTPError as exc:
            raise ProviderError("robokassa_unavailable") from exc
        root = ElementTree.fromstring(text)  # noqa: S314 ответ Robokassa по HTTPS
        ns = {"r": "http://merchant.roboxchange.com/WebService/"}
        op_key = root.findtext("r:Info/r:OpKey", namespaces=ns) or root.findtext("Info/OpKey")
        if not op_key:
            raise ProviderError("robokassa_opkey_missing")
        return op_key

    def _refund_jwt(self, *, op_key: str, amount_kopecks: int, description: str) -> str:
        # Компактный HS256 JWT без PyJWT: хватает hmac и hashlib из stdlib.
        if not self._password3:
            raise ProviderError("robokassa_refunds_not_configured")

        def b64url(data: bytes) -> str:
            return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

        header = b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
        payload_obj = {
            "OpKey": op_key,
            "RefundSum": float(_money(amount_kopecks)),
            "InvoiceItems": [
                {
                    "Name": description[:128] or self._description_default,
                    "Quantity": 1,
                    "Cost": float(_money(amount_kopecks)),
                    "Tax": self._receipt_tax,
                    "PaymentMethod": "full_payment",
                    "PaymentObject": "service",
                }
            ],
        }
        payload = b64url(
            json.dumps(payload_obj, ensure_ascii=False, separators=(",", ":")).encode()
        )
        signing_input = f"{header}.{payload}".encode()
        sig = hmac.new(self._password3.encode("utf-8"), signing_input, hashlib.sha256).digest()
        return f"{header}.{payload}.{b64url(sig)}"
