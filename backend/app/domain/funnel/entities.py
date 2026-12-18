import uuid
from datetime import datetime

from app.domain.entities import Entity


class FunnelEvent(Entity):
    id: uuid.UUID
    visitor_hash: str
    step: str
    day: str
    reason: str | None = None
    created_at: datetime
