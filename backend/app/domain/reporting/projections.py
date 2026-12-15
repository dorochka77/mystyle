"""Проекции админки: без HTTP, ORM и доступа к файлам пользователей."""

import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Summary:
    users: int
    payments_succeeded: int
    revenue_kopecks: int
    refunds_kopecks: int
    fulfilled: int
    processing: int
    failed: int
    needs_review: int
    recorded_generation_cost_kopecks: int
    order_videos_without_reported_cost: int
    customer_generation_cost_kopecks: int
    example_generation_cost_kopecks: int
    examples_without_reported_cost: int


@dataclass(frozen=True)
class UserRow:
    id: uuid.UUID
    email: str
    created_at: datetime
    orders: int
    free_access: bool = False


@dataclass(frozen=True)
class UserOrderRow:
    id: uuid.UUID
    created_at: datetime
    template: str
    amount_kopecks: int
    status: str
    generation_status: str | None
    kind: str
    video_ready: bool


@dataclass(frozen=True)
class GenerationRow:
    """Одна генерация покупателя для истории в админке. id — номер заказа, для ссылки на файл."""

    id: uuid.UUID
    created_at: datetime
    email: str | None
    template: str
    amount_kopecks: int
    kind: str
    status: str
    order_status: str
    video_ready: bool
    source: str = "customer"


@dataclass(frozen=True)
class GenerationPhoto:
    """Входное фото генерации. position — порядок в заказе, для ссылки на файл, не для экрана."""

    position: int
    label: str


@dataclass(frozen=True)
class GenerationDetail:
    """Карточка заказа в админке: ролик, промпт, расход и входные фото."""

    id: uuid.UUID
    created_at: datetime
    email: str | None
    template: str
    amount_kopecks: int
    kind: str
    status: str | None
    order_status: str
    video_ready: bool
    prompt: str
    cost_kopecks: int | None
    error: str | None
    photos: list[GenerationPhoto]
    source: str = "customer"


def photo_labels(fields: object, bindings: list[tuple[int, str]]) -> list[GenerationPhoto]:
    """Подписи входных фото из полей товара. Без подписи — «Фото», несколько — с номером."""
    names: dict[str, str] = {}
    if isinstance(fields, list):
        for field in fields:
            if not isinstance(field, dict) or field.get("type") != "photo":
                continue
            key, label = field.get("key"), field.get("label")
            if isinstance(key, str) and isinstance(label, str) and label.strip():
                names[key] = label.strip()
    totals: dict[str, int] = {}
    for _, key in bindings:
        totals[key] = totals.get(key, 0) + 1
    seen: dict[str, int] = {}
    photos: list[GenerationPhoto] = []
    for position, key in bindings:
        seen[key] = seen.get(key, 0) + 1
        base = names.get(key, "Фото")
        label = f"{base} · {seen[key]}" if totals[key] > 1 else base
        photos.append(GenerationPhoto(position, label))
    return photos


@dataclass(frozen=True)
class PaymentRow:
    id: uuid.UUID
    order_id: uuid.UUID
    email: str | None
    template: str
    amount_kopecks: int
    payment_status: str
    order_status: str
    generation_status: str | None
    provider_payment_id: str | None
    receipt_status: str | None
    email_status: str | None
    receipt_url: str | None
    created_at: datetime
    # Возврат по заказу: None — возврата не было.
    refund_status: str | None = None


@dataclass(frozen=True)
class Page[T]:
    items: list[T]
    total: int
    limit: int
    offset: int
