"""Bounded retention with ordered source locks and shared-use protection."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from app.application.retention.ports import Repository
from app.domain.generation.entities import TemplateRun
from app.domain.orders.entities import Order
from app.domain.photos.entities import Photo
from app.domain.photos.keys import frame_key
from app.domain.razbor.entities import (
    DRAW_SOURCE,
    PDF_CACHE,
    PDF_CACHE_LEGACY,
    PDF_CACHE_PREVIOUS,
    PDF_CACHE_V6,
    PDF_CACHE_V7,
    PDF_CACHE_V8,
    PORTRAIT,
)
from app.domain.retention.policy import (
    CHALLENGE_KEEP,
    DONE,
    EXTERNAL_ACTIVE,
    FREE_PREVIEW_KEEP,
    PURGED,
    RAZBOR_KEEP,
    UNPAID_KEEP,
    VIDEO_KEEP,
    aware,
    video_deadline,
)

BATCH_SIZE = 500


def _orders_for_photo(session: Repository, identifier: uuid.UUID) -> list[Order]:
    return session.orders_for_photo(identifier)


def _payment_open(session: Repository, order: Order) -> bool:
    return session.payment_open(order.id)


def _photo_free(session: Repository, photo: Photo, now: datetime) -> bool:
    for order in _orders_for_photo(session, photo.id):
        generation = session.generation_for_order(order.id)
        if generation is not None and generation.status in EXTERNAL_ACTIVE:
            return False
        if order.status not in (*DONE, "awaiting_payment"):
            return False
        if order.status == "awaiting_payment" and (
            aware(order.created_at) > now - UNPAID_KEEP or _payment_open(session, order)
        ):
            return False
    active_admin = session.active_admin_use(photo.id)
    return active_admin is None


def _delete_photo_files(photo: Photo, delete_object: Callable[[str], None]) -> None:
    if photo.s3_key:
        delete_object(photo.s3_key)
    delete_object(frame_key(photo.id))


def _purge_locked(
    session: Repository,
    photos: dict[uuid.UUID, Photo],
    delete_object: Callable[[str], None],
    now: datetime,
) -> bool:
    changed = False
    for photo in photos.values():
        if photo.status != PURGED and _photo_free(session, photo, now):
            _delete_photo_files(photo, delete_object)
            photo.status = PURGED
            changed = True
    return changed


def purge(
    session: Repository, delete_object: Callable[[str], None], now: datetime | None = None
) -> tuple[int, int]:
    now = now or datetime.now(UTC)

    photos = session.unattached_photos_due(now, BATCH_SIZE)
    removed = 0
    for photo in photos:
        if _orders_for_photo(session, photo.id) or session.admin_binding_exists(photo.id):
            continue
        _delete_photo_files(photo, delete_object)
        session.delete_photo(photo)
        removed += 1
    session.flush()
    result = session.delete_challenges_before(now - CHALLENGE_KEEP)
    session.commit()
    return removed, result


def purge_order_sources(
    session: Repository,
    order: Order,
    delete_object: Callable[[str], None],
    now: datetime | None = None,
) -> bool:
    now = now or datetime.now(UTC)
    photos = session.lock_photos([identifier for _, identifier in session.order_bindings(order)])
    session.refresh(order)
    if order.status not in DONE and not (
        order.status == "awaiting_payment"
        and aware(order.created_at) <= now - UNPAID_KEEP
        and not _payment_open(session, order)
    ):
        session.commit()
        return False
    changed = _purge_locked(session, photos, delete_object, now)
    session.commit()
    return changed


def purge_orders(
    session: Repository, delete_object: Callable[[str], None], now: datetime | None = None
) -> int:
    now = now or datetime.now(UTC)
    cursor: uuid.UUID | None = None
    done = 0

    while True:
        orders = session.orders_due(now, cursor, BATCH_SIZE)
        if not orders:
            break
        cursor = orders[-1].id
        for order in orders:
            changed = purge_order_sources(session, order, delete_object, now)
            generation = session.generation_for_order(order.id)
            if (
                order.status in DONE
                and generation is not None
                and generation.video_s3_key
                and now >= video_deadline(generation.finished_at, order.paid_at, order.created_at)
            ):
                delete_object(generation.video_s3_key)
                generation.video_s3_key = None
                changed = True
            session.commit()
            done += int(changed)
        if len(orders) < BATCH_SIZE:
            break
    return done


def purge_template_run_sources(
    session: Repository, run: TemplateRun, delete_object: Callable[[str], None]
) -> bool:
    photos = session.lock_photos([identifier for _, identifier in session.run_bindings(run.id)])
    session.refresh(run, with_for_update=True)
    if run.status not in ("succeeded", "failed") or run.source_purged:
        session.commit()
        return False
    changed = _purge_locked(session, photos, delete_object, datetime.now(UTC))
    if run.frame_s3_key:
        delete_object(run.frame_s3_key)
        changed = True
    run.source_purged = all(photo.status == PURGED for photo in photos.values())
    session.commit()
    return changed


def purge_template_runs_sources(
    session: Repository, delete_object: Callable[[str], None], now: datetime | None = None
) -> int:
    now = now or datetime.now(UTC)
    cursor: uuid.UUID | None = None
    processed = 0
    while True:
        runs = session.completed_runs_with_sources(cursor, BATCH_SIZE)
        if not runs:
            break
        cursor = runs[-1].id
        for run in runs:
            purge_template_run_sources(session, run, delete_object)
        processed += len(runs)
        if len(runs) < BATCH_SIZE:
            break
    # Selected examples are independent copies under examples/. These temporary results expire.
    expired = session.expired_admin_videos(now - VIDEO_KEEP, BATCH_SIZE)
    for run in expired:
        if run.video_s3_key:
            delete_object(run.video_s3_key)
            run.video_s3_key = None
    session.commit()
    return processed


def razbor_files(order_id: uuid.UUID, image_keys: dict[str, str] | None) -> list[str]:
    """Всё, что разбор оставляет в хранилище: картинки, копия лица и собранный PDF."""
    base = f"orders/{order_id}/razbor"
    return [
        *(image_keys or {}).values(),
        f"{base}/{PORTRAIT}.jpg",
        f"{base}/{DRAW_SOURCE}.jpg",
        f"{base}/{PDF_CACHE}",
        f"{base}/{PDF_CACHE_LEGACY}",
        f"{base}/{PDF_CACHE_PREVIOUS}",
        f"{base}/{PDF_CACHE_V6}",
        f"{base}/{PDF_CACHE_V7}",
        f"{base}/{PDF_CACHE_V8}",
        # Копии PDF с наборами оттенков: -c1, -c2 и дальше по числу готовых наборов.
        *(f"{base}/{PDF_CACHE.replace('.pdf', f'-c{n}.pdf')}" for n in range(1, 13)),
        *(f"{base}/{PDF_CACHE_V7.replace('.pdf', f'-c{n}.pdf')}" for n in range(1, 13)),
        *(f"{base}/{PDF_CACHE_V8.replace('.pdf', f'-c{n}.pdf')}" for n in range(1, 13)),
    ]


def purge_razbor_results(
    session: Repository, delete_object: Callable[[str], None], now: datetime | None = None
) -> int:
    """Через RAZBOR_KEEP после готовности разбор удаляется целиком: файлы и текст."""
    now = now or datetime.now(UTC)
    done = 0
    while True:
        reports = session.razbor_results_due(now - RAZBOR_KEEP, BATCH_SIZE)
        if not reports:
            break
        for report in reports:
            for key in razbor_files(report.order_id, report.image_keys):
                delete_object(key)
            report.image_keys = None
            report.report = None
            report.purged_at = now
            done += 1
        session.commit()
    return done


def purge_free_previews(
    session: Repository, delete_object: Callable[[str], None], now: datetime | None = None
) -> int:
    """Стирает устаревшие векторы лиц и через FREE_PREVIEW_KEEP удаляет превью из S3 и БД."""
    now = now or datetime.now(UTC)
    session.clear_free_preview_embeddings()
    session.commit()
    done = 0
    while True:
        previews = session.free_previews_due(now - FREE_PREVIEW_KEEP, BATCH_SIZE)
        if not previews:
            break
        for preview in previews:
            if preview.image_key:
                delete_object(preview.image_key)
                preview.image_key = None
            preview.report = None
            preview.face_embedding = None
            done += 1
        session.commit()
    return done
