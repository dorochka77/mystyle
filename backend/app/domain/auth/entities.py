"""Domain records, independent of persistence and delivery frameworks."""

import uuid
from datetime import datetime

from app.domain.entities import Entity


class User(Entity):
    id: uuid.UUID
    email: str
    created_at: datetime
    free_access: bool = False


class Consent(Entity):
    id: uuid.UUID
    user_id: uuid.UUID
    document: str
    version: str
    accepted_at: datetime


class LoginChallenge(Entity):
    id: uuid.UUID
    email_hash: str
    code_hash: str
    attempts: int
    expires_at: datetime
    resend_after: datetime
    consumed_at: datetime | None = None
    created_at: datetime
