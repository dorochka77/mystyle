"""Разбор: запись о выполнении одного заказа «разбор лица и стиля»."""

import uuid
from datetime import datetime

from app.domain.entities import Entity

# Шаги в порядке выполнения: их видит покупатель на экране ожидания.
STEP_CHECK = "check"
STEP_ANALYSIS = "analysis"
STEP_DRAW = "draw"
STEP_DONE = "done"
STEPS = (STEP_CHECK, STEP_ANALYSIS, STEP_DRAW, STEP_DONE)


class OrderReport(Entity):
    id: uuid.UUID
    order_id: uuid.UUID
    # queued → running → succeeded | failed
    status: str
    step: str
    images_done: int
    images_total: int
    # Текстовый разбор: форма лица, цветотип, выбранные стрижки и оттенки, одежда.
    report: dict[str, object] | None = None
    # Ключи готовых картинок в хранилище: {id варианта: ключ}.
    image_keys: dict[str, str] | None = None
    error: str | None = None
    cost_kopecks: int
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
