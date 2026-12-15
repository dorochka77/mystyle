"""Domain records, independent of persistence and delivery frameworks."""

import uuid
from datetime import datetime

from app.domain.entities import Entity

# customer — обычная покупка через Robokassa; admin — проверка из админки без оплаты.
SOURCE_CUSTOMER = "customer"
SOURCE_ADMIN = "admin"


class Order(Entity):
    id: uuid.UUID
    draft_token_hash: str
    user_id: uuid.UUID | None = None
    photo_id: uuid.UUID | None = None
    media_fingerprint: str | None = None
    # Шаблон можно удалить: заказ хранит его название и адрес сам.
    product_id: int | None = None
    product_title: str
    product_slug: str
    duration_s: int
    recipe_snapshot: dict[str, object] | None = None
    prompt: str
    inputs: list[list[str]] | None = None
    amount_kopecks: int
    currency: str
    status: str
    created_at: datetime
    paid_at: datetime | None = None
    share_token: str
    gift_from: str | None = None
    gift_message: str | None = None
    source: str = SOURCE_CUSTOMER
    promo_code: str | None = None


class OrderPhoto(Entity):
    order_id: uuid.UUID
    position: int
    field_key: str
    photo_id: uuid.UUID
