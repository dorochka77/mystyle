"""Выполнение оплаченного разбора по шагам. Шаг пишется в БД до работы, экран его видит."""

import logging
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.razbor.ports import Repository
from app.domain.orders.entities import Order
from app.domain.razbor.entities import (
    STEP_ANALYSIS,
    STEP_CHECK,
    STEP_DONE,
    STEP_DRAW,
    OrderReport,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DrawJob:
    """Одна картинка: id варианта (стрижка или оттенок) и текст запроса к модели рисования."""

    key: str
    prompt: str


@dataclass(frozen=True)
class Analysis:
    report: dict[str, object]
    jobs: list[DrawJob]
    cost_kopecks: int = 0


@dataclass(frozen=True)
class Drawn:
    data: bytes
    cost_kopecks: int = 0


@dataclass
class Deps:
    load_photo: Callable[[str], bytes]
    # Причина отказа по качеству фото или None.
    check_photo: Callable[[bytes], str | None]
    analyze: Callable[[bytes], Analysis]
    draw: Callable[[bytes, str], Drawn]
    save_image: Callable[[str, bytes], None]
    max_parallel: int = 4
    notify: Callable[[Order], None] | None = None
    cleanup_sources: Callable[[Order], None] | None = None


def _draw_once_more(deps: Deps, photo: bytes, job: DrawJob) -> Drawn:
    """Одна картинка из шестнадцати не должна ронять весь разбор: при сбое рисуем ещё раз."""
    try:
        return deps.draw(photo, job.prompt)
    except Exception:
        log.warning("razbor draw retry variant=%s", job.key, exc_info=True)
        return deps.draw(photo, job.prompt)


def image_key(order_id: uuid.UUID, variant: str) -> str:
    return f"orders/{order_id}/razbor/{variant}.jpg"


def _now() -> datetime:
    return datetime.now(UTC)


def _fail(session: Repository, r: OrderReport, order: Order, error: str) -> None:
    """Окончательный сбой. Решение о возврате принимает человек."""
    log.warning("razbor failed order=%s error=%s", order.id, error)
    r.status = "failed"
    r.error = error[:300]
    r.finished_at = _now()
    order.status = "failed"
    session.commit()


def _step(session: Repository, r: OrderReport, step: str) -> None:
    r.step = step
    session.commit()


def process_report(session: Repository, deps: Deps, report_id: uuid.UUID) -> None:
    """Один разбор от проверки фото до готовых картинок. Платный вызов не повторяется."""
    if session.claim_report(report_id) is None:
        return
    row = session.report_order(report_id)
    if row is None:
        return
    r, order = row
    r.started_at = _now()
    _step(session, r, STEP_CHECK)
    photo = session.get_photo(order.photo_id) if order.photo_id else None
    if photo is None:
        _fail(session, r, order, "photo_missing")
        return
    if photo.s3_key is None:
        _fail(session, r, order, "photo_unavailable")
        return
    try:
        data = deps.load_photo(photo.s3_key)
    except Exception:
        log.exception("razbor photo load failed order=%s", order.id)
        _fail(session, r, order, "photo_unavailable")
        return
    try:
        refusal = deps.check_photo(data)
    except Exception:
        log.exception("razbor photo check failed order=%s", order.id)
        _fail(session, r, order, "check_failed")
        return
    if refusal is not None:
        _fail(session, r, order, f"retake:{refusal}")
        return
    _step(session, r, STEP_ANALYSIS)
    try:
        analysis = deps.analyze(data)
    except Exception:
        log.exception("razbor analysis failed order=%s", order.id)
        _fail(session, r, order, "analysis_failed")
        return
    r.report = analysis.report
    r.cost_kopecks += analysis.cost_kopecks
    r.images_total = len(analysis.jobs)
    r.images_done = 0
    r.image_keys = {}
    r.step = STEP_DRAW
    session.commit()
    keys: dict[str, str] = {}
    failed: list[str] = []
    workers = max(1, deps.max_parallel)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_draw_once_more, deps, data, j): j for j in analysis.jobs}
        for f in as_completed(futures):
            job = futures[f]
            try:
                drawn = f.result()
                key = image_key(order.id, job.key)
                deps.save_image(key, drawn.data)
            except Exception:
                log.exception("razbor draw failed order=%s variant=%s", order.id, job.key)
                failed.append(job.key)
                continue
            keys[job.key] = key
            r.images_done = len(keys)
            r.image_keys = dict(keys)
            r.cost_kopecks += drawn.cost_kopecks
            session.commit()
    if failed:
        # Неполный разбор не отдаём: решает человек (возврат или повтор вручную).
        _fail(session, r, order, "draw_failed:" + ",".join(sorted(failed)))
        _cleanup(deps, order)
        return
    r.step = STEP_DONE
    r.status = "succeeded"
    r.finished_at = _now()
    r.error = None
    order.status = "fulfilled"
    session.commit()
    _cleanup(deps, order)
    if deps.notify is not None and order.user_id is not None:
        try:
            deps.notify(order)
        except Exception:
            log.exception("razbor ready mail failed order=%s", order.id)


def _cleanup(deps: Deps, order: Order) -> None:
    if deps.cleanup_sources is not None:
        try:
            deps.cleanup_sources(order)
        except Exception:
            log.exception("razbor source cleanup failed order=%s", order.id)
