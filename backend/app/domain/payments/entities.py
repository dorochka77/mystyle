"""Domain records, independent of persistence and delivery frameworks."""

import uuid
from datetime import datetime

from app.domain.entities import Entity


class PaymentAttempt(Entity):
    id: uuid.UUID
    order_id: uuid.UUID
    sequence: int
    provider: str
    idempotence_key: str
    provider_payment_id: str | None = None
    amount_kopecks: int
    status: str
    confirmation_url: str | None = None
    created_at: datetime
    updated_at: datetime


class Refund(Entity):
    id: uuid.UUID
    order_id: uuid.UUID
    payment_attempt_id: uuid.UUID
    idempotence_key: str
    amount_kopecks: int
    reason: str
    status: str
    provider_refund_id: str | None = None
    created_at: datetime
    updated_at: datetime
