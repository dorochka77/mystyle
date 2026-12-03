"""Domain records, independent of persistence and delivery frameworks."""

import uuid
from datetime import datetime

from app.domain.entities import Entity


class SystemFlag(Entity):
    key: str
    enabled: bool
    updated_at: datetime


class ProviderGate(Entity):
    provider: str


class OrderVideo(Entity):
    id: uuid.UUID
    order_id: uuid.UUID
    provider: str
    model: str
    resolution: str
    status: str
    provider_job_id: str | None = None
    attempts: int
    cost_kopecks: int
    settled_cost_kopecks: int
    error: str | None = None
    video_s3_key: str | None = None
    submitted_at: datetime | None = None
    finished_at: datetime | None = None
    # Письмо «ролик готов»: None — не нужно, pending — ждёт отправки, sent, failed.
    ready_mail_status: str | None = None
    ready_mail_attempts: int = 0
    created_at: datetime
    updated_at: datetime


class TemplateRun(Entity):
    id: uuid.UUID
    # Черновик Студии, из которого запущен прогон; шаблон, созданный по его успеху.
    template_id: int | None = None
    product_id: int | None = None
    created_by: uuid.UUID | None = None
    prompt: str
    duration_s: int
    provider: str
    model: str
    resolution: str
    recipe_snapshot: dict[str, object] | None = None
    status: str
    provider_job_id: str | None = None
    cost_kopecks: int
    error: str | None = None
    source_purged: bool
    frame_s3_key: str | None = None
    video_s3_key: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class TemplateRunPhoto(Entity):
    run_id: uuid.UUID
    position: int
    field_key: str
    photo_id: uuid.UUID
