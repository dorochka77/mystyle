"""Контракт Robokassa без сетевых вызовов."""

import hashlib
import uuid
from urllib.parse import parse_qs, urlparse

from app.infrastructure.payments.robokassa import RobokassaProvider, inv_id_from_attempt


def provider() -> RobokassaProvider:
    return RobokassaProvider(
        merchant_login="demo",
        password1="pass1",
        password2="pass2",
        public_url="https://myfacestyle.ru",
        test_mode=True,
        receipt_tax="none",
    )


def test_create_builds_signed_test_url_with_stable_invid() -> None:
    attempt = str(uuid.uuid4())
    p = provider()
    args = {
        "idempotence_key": "same-key",
        "amount_kopecks": 19900,
        "description": "MyFace Style: разбор",
        "return_url": f"/orders/{uuid.uuid4()}",
        "customer_email": "buyer@example.com",
        "attempt_id": attempt,
    }
    one = p.create(**args)  # type: ignore[arg-type]
    two = p.create(**args)  # type: ignore[arg-type]
    assert one == two
    assert one.id == str(inv_id_from_attempt(attempt))
    assert one.status == "pending"
    assert one.amount_kopecks == 19900
    assert one.confirmation_url
    query = parse_qs(urlparse(one.confirmation_url).query)
    assert query["MerchantLogin"] == ["demo"]
    assert query["OutSum"] == ["199.00"]
    assert query["IsTest"] == ["1"]
    assert query["Shp_attempt"] == [attempt]
    assert "SignatureValue" in query
    assert "Receipt" in query


def test_result_signature_roundtrip() -> None:
    p = provider()
    attempt = str(uuid.uuid4())
    created = p.create(
        idempotence_key="k",
        amount_kopecks=19900,
        description="x",
        return_url="/orders/1",
        customer_email="a@b.c",
        attempt_id=attempt,
    )
    out_sum = "199.00"
    inv = created.id

    raw = f"{out_sum}:{inv}:pass2:Shp_attempt={attempt}"
    sig = hashlib.md5(raw.encode()).hexdigest()  # noqa: S324 так подписывает Robokassa
    assert p.result_signature_ok(out_sum=out_sum, inv_id=inv, signature=sig, shp_attempt=attempt)
    observed = p.payment_from_result(out_sum=out_sum, inv_id=inv, shp_attempt=attempt)
    assert observed.status == "succeeded"
    assert observed.amount_kopecks == 19900


def test_payment_signature_uses_urlencoded_receipt() -> None:
    import hashlib

    attempt = str(uuid.uuid4())
    p = provider()
    created = p.create(
        idempotence_key="k",
        amount_kopecks=19900,
        description="MyFace Style: разбор",
        return_url="/orders/1",
        customer_email="a@b.c",
        attempt_id=attempt,
    )
    query = parse_qs(urlparse(created.confirmation_url).query)
    receipt_in_url = query["Receipt"][0]
    # parse_qs декодирует один раз: остаётся URL-кодированный JSON, как в подписи.
    assert "%" in receipt_in_url
    success = "https://myfacestyle.ru/orders/1"
    # В подпись SuccessUrl2 и FailUrl2 входят без URL-кодирования.
    base = (
        f"demo:199.00:{created.id}:{receipt_in_url}:"
        f"{success}:GET:{success}:GET:pass1:Shp_attempt={attempt}"
    )
    expected = hashlib.md5(base.encode()).hexdigest()  # noqa: S324 так подписывает Robokassa
    assert query["SignatureValue"][0].lower() == expected


def test_payment_url_overrides_return_to_order_page() -> None:
    p = provider()
    created = p.create(
        idempotence_key="k",
        amount_kopecks=19900,
        description="x",
        return_url="/orders/abc",
        customer_email="a@b.c",
        attempt_id=str(uuid.uuid4()),
    )
    query = parse_qs(urlparse(created.confirmation_url).query)
    assert query["SuccessUrl2"] == ["https://myfacestyle.ru/orders/abc"]
    assert query["FailUrl2"] == ["https://myfacestyle.ru/orders/abc"]
    assert query["SuccessUrl2Method"] == ["GET"]
    assert query["FailUrl2Method"] == ["GET"]
    assert "SuccessURL" not in query
    assert "FailURL" not in query
