"""Подделки внешних сервисов. Живут только в тестах, в продукт не попадают."""

import secrets
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.domain.payments.provider import ProviderError, ProviderPayment, ProviderRefund
from app.infrastructure.persistence.models import Category, Product

# Адрес из официального списка ЮKassa: уведомления с него принимаются.
ROBOKASSA_IP = "185.59.216.65"


@dataclass
class FakePayment:
    id: str
    idempotence_key: str
    amount_kopecks: int
    description: str
    return_url: str
    status: str = "pending"
    currency: str = "RUB"
    attempt_id: str = ""


@dataclass
class FakeProvider:
    """ЮKassa в памяти: те же гарантии идемпотентности, статус меняет тест через decide()."""

    name: str = "fake"
    test_mode: bool = True
    payments: dict[str, FakePayment] = field(default_factory=dict)
    refunds: dict[str, ProviderRefund] = field(default_factory=dict)
    refund_keys: dict[str, str] = field(default_factory=dict)

    @staticmethod
    def _out(p: FakePayment) -> ProviderPayment:
        return ProviderPayment(
            id=p.id,
            status="succeeded" if p.status == "refunded" else p.status,  # type: ignore[arg-type]
            amount_kopecks=p.amount_kopecks,
            confirmation_url=f"https://yoomoney.test/checkout/{p.id}",
            currency=p.currency,
            attempt_id=p.attempt_id,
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
        for p in self.payments.values():
            if p.idempotence_key == idempotence_key:
                return self._out(p)
        p = FakePayment(
            id=f"fake_{secrets.token_hex(12)}",
            idempotence_key=idempotence_key,
            amount_kopecks=amount_kopecks,
            description=description[:128],
            return_url=return_url,
            attempt_id=attempt_id,
        )
        self.payments[p.id] = p
        return self._out(p)

    def get(self, payment_id: str) -> ProviderPayment:
        p = self.payments.get(payment_id)
        if p is None:
            raise ProviderError("payment_not_found")
        return self._out(p)

    def decide(self, payment_id: str, succeed: bool) -> FakePayment:
        p = self.payments[payment_id]
        if p.status == "pending":
            p.status = "succeeded" if succeed else "canceled"
        return p

    def refund(
        self, *, payment_id: str, idempotence_key: str, amount_kopecks: int, description: str
    ) -> ProviderRefund:
        if idempotence_key in self.refund_keys:
            return self.refunds[self.refund_keys[idempotence_key]]
        p = self.payments.get(payment_id)
        if p is None or p.status not in ("succeeded", "refunded"):
            raise ProviderError("payment_not_refundable")
        if amount_kopecks != p.amount_kopecks:
            raise ProviderError("refund_amount_mismatch")
        p.status = "refunded"
        r = ProviderRefund(
            id=f"refund_{p.id}", status="succeeded", payment_id=p.id, amount_kopecks=amount_kopecks
        )
        self.refunds[r.id] = r
        self.refund_keys[idempotence_key] = r.id
        return r

    def get_refund(self, refund_id: str) -> ProviderRefund:
        r = self.refunds.get(refund_id)
        if r is None:
            raise ProviderError("refund_not_found")
        return r

    def set_refund_status(self, refund_id: str, status: str) -> None:
        self.refunds[refund_id] = replace(self.refunds[refund_id], status=status)  # type: ignore[arg-type]


def notify(app: FastAPI, object_id: str, event: str = "payment.succeeded") -> int:
    """Уведомление Robokassa с её адреса. Возвращает HTTP-статус ответа."""
    if not event.startswith(("payment.", "refund.")):
        return 200
    client = TestClient(app, client=(ROBOKASSA_IP, 443))
    if event.startswith("refund."):
        return client.post(
            "/api/payments/robokassa/refund-hook",
            data={"RefundId": object_id},
        ).status_code
    return client.post(
        "/api/payments/robokassa/result",
        data={
            "OutSum": "199.00",
            "InvId": object_id,
            "SignatureValue": "test",
            "Shp_attempt": "",
        },
    ).status_code


def category(**kw: object) -> Category:
    data: dict[str, object] = {
        "id": 1,
        "name": "Воспоминания",
        "slug": "memories",
        "kind": "video",
        "sort_order": 1,
        "created_at": datetime.now(UTC),
    }
    data.update(kw)
    return Category(**data)


def template(**kw: object) -> Product:
    """Готовый шаблон со всеми обязательными данными: видео, превью, рецепт, цена."""
    slug = str(kw.get("slug", "noir"))
    data: dict[str, object] = {
        "description": "Описание",
        "duration_s": 10,
        "price_kopecks": 25000,
        "is_active": True,
        "generation_config": {
            "model": "stub/video",
            "image_mode": "first_frame",
            "resolution": "720p",
        },
        "example_video_s3_key": f"examples/{slug}.mp4",
        "poster_s3_key": f"posters/{slug}.jpg",
        "example_snapshot": {},
        "fields": [{"type": "photo", "key": "photo", "label": "Фото", "count": 1}],
    }
    data.update(kw)
    return Product(**data)
