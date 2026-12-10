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


RAZBOR_KEY = "razbor"
RAZBOR_SLUG = "razbor"
# Уменьшенная копия лица клиента для PDF. Исходник удаляется сразу после разбора,
# копия живёт вместе с готовыми картинками и уходит с ними через RAZBOR_KEEP.
PORTRAIT = "portrait"
# Кэш PDF на A4. Номер в имени меняем при смене формата, чтобы не отдавать старую вёрстку.
PDF_CACHE = "razbor-v6.pdf"
# Прежние имена кэша: уборка удаляет и их, если файлы ещё лежат в хранилище.
PDF_CACHE_LEGACY = "razbor.pdf"
PDF_CACHE_PREVIOUS = "razbor-v5.pdf"


def razbor_marker(example_snapshot: dict[str, object] | None) -> dict[str, object] | None:
    """Товар «разбор» отмечен в снимке примера; видео-рецепт у него формальный."""
    marker = (example_snapshot or {}).get(RAZBOR_KEY)
    return marker if isinstance(marker, dict) else None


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
    # Срок хранения вышел: файлы и текст удалены.
    purged_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
