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
# Ручная пауза: планировщик такой разбор не отправляет и не перезапускает.
PAUSED = "paused"


RAZBOR_KEY = "razbor"
RAZBOR_SLUG = "razbor"
# Уменьшенная копия лица клиента для PDF. Исходник удаляется сразу после разбора,
# копия живёт вместе с готовыми картинками и уходит с ними через RAZBOR_KEEP.
PORTRAIT = "portrait"
# Кэш PDF на A4. Номер в имени меняем при смене формата, чтобы не отдавать старую вёрстку.
PDF_CACHE = "razbor-v9.pdf"
# Прежние имена кэша: уборка удаляет и их, если файлы ещё лежат в хранилище.
PDF_CACHE_LEGACY = "razbor.pdf"
PDF_CACHE_PREVIOUS = "razbor-v5.pdf"
PDF_CACHE_V6 = "razbor-v6.pdf"
PDF_CACHE_V7 = "razbor-v7.pdf"
PDF_CACHE_V8 = "razbor-v8.pdf"
# Карта макияжа: мягкие зоны на лучшем образе клиента (ключ в image_keys, рядом с образами).
MAKEUP_MAP = "makeup_map"
# Подготовленное фото (голова-плечи на ровном фоне), с которого рисуются образы.
# Нужно кнопке «Перегенерировать образ»; живёт и удаляется вместе с картинками.
DRAW_SOURCE = "draw_source"
# Бесплатных перегенераций одной картинки на заказ (решение Jaja 11.12.2026).
REGEN_FREE = 3

# Доплата «Образ в других цветах»: одна стрижка из разбора в четырёх других оттенках.
# Отдельный заказ со своей оплатой; картинки ложатся в разбор родительского заказа.
COLORS_KEY = "colors"
COLORS_SLUG = "razbor-colors"
COLORS_TITLE = "Образ в других цветах"
COLORS_PRICE_KOPECKS = 9900
COLORS_SHADES = 4
# Состояние набора: ждёт оплату → оплачен и ждёт очередь → рисуется → готов | сбой.
COLORS_AWAITING = "awaiting_payment"
COLORS_QUEUED = "queued"
COLORS_RUNNING = "running"
COLORS_DONE = "done"
COLORS_FAILED = "failed"


def colors_marker(snapshot: dict[str, object] | None) -> dict[str, object] | None:
    """Заказ-доплата: в снимке id родительского заказа и ключ образа."""
    marker = (snapshot or {}).get(COLORS_KEY)
    return marker if isinstance(marker, dict) else None


def pdf_cache_name(color_sets: object) -> str:
    """Имя кэша PDF. Готовый набор оттенков меняет файл, поэтому число наборов входит в имя."""
    done = sum(
        1
        for e in (color_sets if isinstance(color_sets, list) else [])
        if isinstance(e, dict) and e.get("status") == COLORS_DONE
    )
    return PDF_CACHE if done == 0 else PDF_CACHE.replace(".pdf", f"-c{done}.pdf")


def colors_variant(look: str, index: int) -> str:
    return f"{look}_c{index + 1}"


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
    # Перегенерации: сколько уже потрачено из REGEN_FREE и какие картинки ждут перерисовки.
    regenerations_used: int = 0
    # Сколько раз разбор запускался, считая повторы после падения воркера.
    attempts: int = 0
    regen_queue: list[str] | None = None
    # Купленные доплаты «Образ в других цветах»: [{look, order_id, status, looks: [...]}].
    color_sets: list[dict[str, object]] | None = None
    created_at: datetime
    updated_at: datetime


class FreePreview(Entity):
    """Бесплатный мини-разбор до оплаты: форма лица, цветотип, палитра и 1 образ с водяным знаком."""

    id: uuid.UUID
    photo_id: uuid.UUID
    draft_token_hash: str
    visitor_hash: str
    device_hash: str
    ip_hash: str
    day: str
    # queued -> running -> succeeded | failed | limited
    status: str
    limit_reason: str | None = None
    error_code: str | None = None
    report: dict[str, object] | None = None
    image_key: str | None = None
    face_embedding: list[float] | None = None
    cost_kopecks: int = 0
    created_at: datetime
    finished_at: datetime | None = None
