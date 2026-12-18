"""Domain records, independent of persistence and delivery frameworks."""

import uuid
from datetime import datetime

from app.domain.entities import Entity


class Photo(Entity):
    id: uuid.UUID
    draft_token_hash: str
    visitor_hash: str | None = None
    user_id: uuid.UUID | None = None
    s3_key: str | None = None
    width: int | None = None
    height: int | None = None
    size_bytes: int | None = None
    status: str
    reject_code: str | None = None
    face_x: int | None = None
    face_y: int | None = None
    face_w: int | None = None
    face_h: int | None = None
    created_at: datetime
    expires_at: datetime
