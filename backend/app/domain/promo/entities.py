"""Промокод на разбор."""

import uuid
from datetime import datetime

from app.domain.entities import Entity


class PromoCode(Entity):
    id: uuid.UUID
    code: str
    note: str
    price_kopecks: int
    is_active: bool
    created_at: datetime
