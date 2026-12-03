"""Durable NPD receipt outbox and encrypted tax-session records."""

import uuid
from datetime import datetime

from app.domain.entities import Entity


class NpdReceipt(Entity):
    id: uuid.UUID
    payment_attempt_id: uuid.UUID
    order_id: uuid.UUID
    amount_kopecks: int
    service_name: str
    operation_time: datetime
    customer_email: str | None = None
    receipt_status: str
    email_status: str
    receipt_uuid: str | None = None
    receipt_url: str | None = None
    inn: str | None = None
    cancel_status: str | None = None
    last_error: str | None = None
    submitted_at: datetime | None = None
    email_sent_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class NalogSession(Entity):
    key: str
    inn: str | None = None
    token_expire_in: datetime | None = None
    payload: str
    status: str
    updated_at: datetime
