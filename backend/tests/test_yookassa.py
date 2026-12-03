"""Контракт ЮKassa, без настоящего ключа и сетевых/платных вызовов."""

import json

import httpx
import pytest

from app.domain.payments.provider import ProviderError
from app.infrastructure.payments.yookassa import YooKassaProvider


def payment(**updates: object) -> dict[str, object]:
    return {
        "id": "pay-123",
        "status": "pending",
        "paid": False,
        "test": True,
        "amount": {"value": "499.01", "currency": "RUB"},
        "recipient": {"account_id": "test-shop", "gateway_id": "1"},
        "confirmation": {
            "type": "redirect",
            "confirmation_url": "https://yoomoney.ru/checkout/example",
        },
        **updates,
    }


def provider(handler: object) -> YooKassaProvider:
    return YooKassaProvider(
        shop_id="test-shop",
        secret_key="test-key",
        public_url="https://videograph.example",
        vat_code=1,
        payment_mode="full_payment",
        payment_subject="service",
        tax_system_code=1,
        transport=httpx.MockTransport(handler),
    )  # type: ignore[arg-type]


def test_create_has_stable_key_exact_kopecks_and_receipt() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payment())

    p = provider(handler)
    args = {
        "idempotence_key": "same-key",
        "amount_kopecks": 49901,
        "description": "Videograph: заказ 123",
        "return_url": "/orders/123",
        "customer_email": "buyer@example.com",
    }
    one = p.create(**args)  # type: ignore[arg-type]
    two = p.create(**args)  # type: ignore[arg-type]
    assert one == two
    assert one.amount_kopecks == 49901
    assert requests[0].url == "https://api.yookassa.ru/v3/payments"
    assert requests[0].headers["Idempotence-Key"] == "same-key"
    assert requests[0].content == requests[1].content
    body = json.loads(requests[0].content)
    assert body["amount"] == {"value": "499.01", "currency": "RUB"}
    assert body["capture"] is True
    assert body["confirmation"]["return_url"] == "https://videograph.example/orders/123"
    assert body["receipt"]["customer"] == {"email": "buyer@example.com"}
    assert body["receipt"]["items"][0]["vat_code"] == 1
    assert body["receipt"]["tax_system_code"] == 1


def test_get_verifies_paid_status_and_id() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/v3/payments/pay-123"
        return httpx.Response(200, json=payment(status="succeeded", paid=True))

    assert provider(handler).get("pay-123").status == "succeeded"


@pytest.mark.parametrize(
    "data",
    [
        payment(status="succeeded", paid=False),
        payment(id="other-payment"),
        payment(test=False),
        payment(recipient={"account_id": "other-shop"}),
        {k: v for k, v in payment().items() if k != "recipient"},
        payment(amount={"value": "499.019", "currency": "RUB"}),
        payment(amount={"value": "NaN", "currency": "RUB"}),
        payment(amount={"value": "0.00", "currency": "RUB"}),
        payment(confirmation={"confirmation_url": "javascript:alert(1)"}),
    ],
)
def test_untrusted_or_inconsistent_response_is_not_payment(data: dict[str, object]) -> None:
    p = provider(lambda _: httpx.Response(200, json=data))
    with pytest.raises(ProviderError):
        p.get("pay-123")


def test_network_timeout_remains_unknown_not_canceled() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    with pytest.raises(ProviderError, match="yookassa_unavailable"):
        provider(timeout).get("pay-123")


def test_create_rejects_unexpected_amount() -> None:
    p = provider(
        lambda _: httpx.Response(200, json=payment(amount={"value": "1.00", "currency": "RUB"}))
    )
    with pytest.raises(ProviderError, match="amount_mismatch"):
        p.create(
            idempotence_key="key",
            amount_kopecks=49901,
            description="Order",
            return_url="/orders/123",
            customer_email="buyer@example.com",
        )


def test_currency_is_passed_through_for_policy_check() -> None:
    data = payment(status="succeeded", paid=True, amount={"value": "499.01", "currency": "USD"})
    assert provider(lambda _: httpx.Response(200, json=data)).get("pay-123").currency == "USD"


def refund_json(**updates: object) -> dict[str, object]:
    return {
        "id": "ref-1",
        "payment_id": "pay-123",
        "status": "succeeded",
        "amount": {"value": "499.01", "currency": "RUB"},
        **updates,
    }


def test_refund_sends_idempotence_key_and_exact_amount() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=refund_json())

    r = provider(handler).refund(
        payment_id="pay-123", idempotence_key="rk", amount_kopecks=49901, description="Возврат"
    )
    assert r.status == "succeeded"
    assert r.amount_kopecks == 49901
    assert requests[0].url == "https://api.yookassa.ru/v3/refunds"
    assert requests[0].headers["Idempotence-Key"] == "rk"
    body = json.loads(requests[0].content)
    assert body == {
        "payment_id": "pay-123",
        "amount": {"value": "499.01", "currency": "RUB"},
        "description": "Возврат",
    }


@pytest.mark.parametrize(
    "data",
    [refund_json(payment_id="other"), refund_json(amount={"value": "1.00", "currency": "RUB"})],
)
def test_refund_mismatch_is_error(data: dict[str, object]) -> None:
    with pytest.raises(ProviderError):
        provider(lambda _: httpx.Response(200, json=data)).refund(
            payment_id="pay-123", idempotence_key="rk", amount_kopecks=49901, description="x"
        )


def test_get_refund_checks_id() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v3/refunds/ref-1"
        return httpx.Response(200, json=refund_json(status="pending"))

    assert provider(handler).get_refund("ref-1").status == "pending"
    with pytest.raises(ProviderError):
        provider(lambda _: httpx.Response(200, json=refund_json(id="ref-2"))).get_refund("ref-1")
