import uuid
from datetime import date, datetime

from app.domain.entities import Entity


class Partner(Entity):
    id: int
    slug: str
    name: str
    percent: int
    note: str
    is_active: bool
    created_at: datetime


class PartnerClick(Entity):
    id: uuid.UUID
    partner_id: int
    visitor_hash: str
    day: str
    created_at: datetime


class PartnerOrder(Entity):
    id: uuid.UUID
    order_id: uuid.UUID
    partner_id: int
    percent: int
    created_at: datetime


class PartnerPayout(Entity):
    id: uuid.UUID
    partner_id: int
    amount_kopecks: int
    paid_on: date
    note: str
    created_at: datetime
