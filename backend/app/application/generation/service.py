"""Выполнение оплаченных заказов без повторных платных запусков и автовозвратов.

Состояние отправки фиксируется до запроса. Неизвестный исход требует проверки,
а не повторной отправки: провайдер мог уже создать платную задачу.
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.application.generation.catalog import ModelCatalog, selected_model
from app.application.generation.execution import (
    validate_result,
    video_request,
)
from app.application.generation.ports import Repository
from app.domain.catalog.recipe import GenerationRecipe
from app.domain.errors import RejectedError, UnavailableError
from app.domain.generation.entities import OrderVideo
from app.domain.generation.execution import (
    InvalidVideoError,
    VideoBusyError,
    VideoProvider,
    VideoProviderError,
    VideoRejectedError,
)
from app.domain.generation.photo import extension, image_type
from app.domain.orders.entities import Order
from app.domain.photos.entities import Photo
from app.domain.razbor.entities import COLORS_AWAITING, COLORS_QUEUED, OrderReport, colors_marker

log = logging.getLogger(__name__)

STOP_FLAG = "generation_stopped"
# Ролик может быть короче или длиннее заказанного на пару секунд: модели округляют.
# Длительность обычного запроса ограничена HTTP-клиентом; зависшая отправка требует сверки.
SUBMISSION_TIMEOUT = timedelta(minutes=2)


@dataclass
class Deps:
    video: VideoProvider
    load_photo: Callable[[Photo], bytes]  # готовый кадр 9:16 по лицу
    save_video: Callable[[str, bytes], None]
    deadline: timedelta
    load_source: Callable[[str], bytes] | None = None
    max_parallel: int = 0
    notify: Callable[[Order], None] | None = None
    cleanup_sources: Callable[[Order], None] | None = None
    # Временная ссылка на объект S3 для провайдера (ролик-референс шаблона).
    share_url: Callable[[str], str] | None = None


def _reference_url(recipe: GenerationRecipe, share_url: Callable[[str], str] | None) -> str | None:
    if recipe.reference_video is None:
        return None
    if share_url is None:
        raise ValueError("reference_video_unavailable")
    return share_url(recipe.reference_video)


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def video_key(order_id: uuid.UUID) -> str:
    return f"videos/{order_id}.mp4"


def photo_key(order_id: uuid.UUID, content_type: str) -> str:
    return f"photos-results/{order_id}.{extension(content_type)}"


def is_photo(snapshot: dict[str, object] | None) -> bool:
    generation = (snapshot or {}).get("generation")
    return isinstance(generation, dict) and generation.get("kind") == "photo"


def is_razbor(snapshot: dict[str, object] | None) -> bool:
    return isinstance((snapshot or {}).get("razbor"), dict)


def stopped(session: Repository) -> bool:
    flag = session.get_systemflag(STOP_FLAG)
    return bool(flag and flag.enabled)


def spent_today_kopecks(session: Repository) -> int:
    start = _now().replace(hour=0, minute=0, second=0, microsecond=0)
    total = session.generation_cost_since(start)
    return int(total or 0)


def enqueue_paid(session: Repository, deps: Deps) -> int:
    """Поставить в очередь все оплаченные заказы без генерации."""
    orders = session.paid_orders()
    for o in orders:
        exists = session.generation_id_for_order(o.id)
        if exists is None:
            if not o.recipe_snapshot:
                # Заказ без запечатанного рецепта генерировать нечем — решает человек.
                log.warning("paid order without template snapshot order=%s", o.id)
                continue
            if colors_marker(o.recipe_snapshot):
                _queue_colors(session, o)
                continue
            if is_razbor(o.recipe_snapshot):
                # Разбор идёт своей задачей с шагами; видео-генерации у него нет.
                session.add_order_report(
                    OrderReport(
                        id=uuid.uuid4(),
                        order_id=o.id,
                        status="queued",
                        step="check",
                        images_done=0,
                        images_total=0,
                        cost_kopecks=0,
                    )
                )
                o.status = "generating"
                continue
            recipe = GenerationRecipe.model_validate(o.recipe_snapshot["generation"])
            session.add_generation(
                OrderVideo(
                    id=uuid.uuid4(),
                    order_id=o.id,
                    provider=deps.video.name,
                    model=recipe.model,
                    resolution=recipe.resolution,
                    status="queued",
                )
            )
        o.status = "generating"
    session.commit()
    return len(orders)


def _queue_colors(session: Repository, order: Order) -> None:
    """Оплачена доплата «Образ в других цветах»: набор в разборе встаёт в очередь рисования.

    Видео и отдельного отчёта у такого заказа нет; картинки рисует конвейер разбора.
    """
    marker = colors_marker(order.recipe_snapshot) or {}
    try:
        parent = uuid.UUID(str(marker.get("parent")))
    except ValueError:
        parent = None
    report = session.lock_report_for_order(parent) if parent else None
    sets = [dict(e) for e in (report.color_sets or [])] if report else []
    hit = False
    for entry in sets:
        if entry.get("order_id") == str(order.id) and entry.get("status") == COLORS_AWAITING:
            entry["status"] = COLORS_QUEUED
            hit = True
    if report is None or not hit:
        # Набор потерян или уже обработан: деньги взяты, решает человек.
        log.warning("paid colors order without set order=%s", order.id)
        order.status = "needs_review"
        return
    report.color_sets = sets
    order.status = "generating"


def _fail(session: Repository, g: OrderVideo, order: Order, error: str) -> None:
    """Окончательный сбой. Решение о возврате принимает человек."""
    log.warning("generation failed order=%s error=%s", order.id, error)
    g.status = "failed"
    g.error = error[:300]
    g.finished_at = _now()
    order.status = "failed"
    session.commit()


def _review(session: Repository, g: OrderVideo, order: Order, error: str) -> None:
    g.status = "submission_unknown"
    g.error = error[:300]
    order.status = "needs_review"
    session.commit()


def _claim_submission(session: Repository, g: OrderVideo, max_parallel: int = 0) -> bool:
    """Сравнение-и-замена: только один конкурент получает право отправить запрос."""
    if not session.provider_available(g.provider, max_parallel):
        session.commit()
        return False
    claimed = session.claim_generation(g.id, _now())
    session.commit()
    session.refresh(g)
    return claimed is not None


def _submit(
    session: Repository,
    deps: Deps,
    g: OrderVideo,
    order: Order,
    *,
    model_catalog: ModelCatalog,
    prepare_images: Callable[..., tuple[bytes, ...]],
    probe_duration: Callable[[bytes], float],
) -> None:
    if deps.video.name != g.provider:
        _review(session, g, order, "provider_configuration_changed")
        return
    bindings = session.order_bindings(order)
    modern = bool(order.recipe_snapshot and order.recipe_snapshot.get("media_version") == 1)
    recipe = (
        GenerationRecipe.model_validate(order.recipe_snapshot["generation"])
        if order.recipe_snapshot
        else GenerationRecipe.model_validate({"model": g.model, "resolution": g.resolution})
    )
    if modern:
        try:
            selected_model(model_catalog, recipe.model).check(
                duration_s=order.duration_s,
                resolution=recipe.resolution,
                image_mode=recipe.image_mode,
                photo_count=len(bindings),
                reference_video=recipe.reference_video is not None,
                audio=recipe.audio,
            )
        except UnavailableError:
            return  # No external submission occurred; retry catalogue lookup, not a paid task.
        except RejectedError as error:
            _fail(session, g, order, error.code)
            return
    if not _claim_submission(session, g, deps.max_parallel):
        return
    try:
        if modern:
            if [[key, str(identifier)] for key, identifier in bindings] != (
                order.recipe_snapshot or {}
            ).get("photos"):
                raise ValueError("media_snapshot_mismatch")
            photos = [session.get_photo(identifier) for _, identifier in bindings]
            if any(photo is None or photo.status == "purged" for photo in photos):
                raise ValueError("photo_missing")
            if deps.load_source is None and photos:
                raise ValueError("source_loader_missing")
            images = prepare_images(
                [p.s3_key for p in photos if p is not None],
                deps.load_source or (lambda _: b""),
                recipe.image_mode,
                recipe.kind,
            )
            image = None
        else:
            photo = session.get_photo(order.photo_id) if order.photo_id else None
            if photo is None:
                raise ValueError("photo_missing")
            image, images = deps.load_photo(photo), ()
        reference_url = _reference_url(recipe, deps.share_url)
    except Exception as error:
        _fail(session, g, order, f"photo_unavailable: {type(error).__name__}")
        return
    req = video_request(
        prompt=order.prompt,
        recipe=recipe,
        image_jpeg=image,
        images_jpeg=images,
        reference_video_url=reference_url,
        duration_s=order.duration_s,
    )
    try:
        job = deps.video.submit(req)
    except VideoBusyError:
        g.status = "queued"
        g.attempts -= 1
        session.commit()
        return
    except VideoRejectedError as e:
        _fail(session, g, order, f"rejected: {e}")
        return
    except VideoProviderError as e:
        _review(session, g, order, f"submit: {e}")
        return
    g.status = "running"
    g.provider_job_id = job.id
    session.commit()
    if job.status == "completed":
        _poll(session, deps, g, order, probe_duration=probe_duration)


def _poll(
    session: Repository,
    deps: Deps,
    g: OrderVideo,
    order: Order,
    *,
    probe_duration: Callable[[bytes], float],
) -> None:
    if deps.video.name != g.provider:
        return  # Never query a different provider for an already running paid task.
    assert g.provider_job_id
    try:
        job = deps.video.get(g.provider_job_id)
    except VideoProviderError:
        return  # спросим в следующий раз
    if job.cost_kopecks:
        g.cost_kopecks = g.settled_cost_kopecks + job.cost_kopecks
    if job.status in {"failed", "cancelled", "expired"}:
        _fail(session, g, order, job.error or "provider_failed")
        return
    if job.status != "completed":
        session.commit()
        return
    try:
        data = deps.video.download(g.provider_job_id)
    except VideoProviderError:
        session.commit()
        return  # скачаем в следующий раз, задача у провайдера живёт
    if is_photo(order.recipe_snapshot):
        content_type = image_type(data)
        if content_type is None:
            _fail(session, g, order, "invalid_photo")
            return
        key = photo_key(order.id, content_type)
    else:
        try:
            validate_result(data, order.duration_s, probe_duration)
        except InvalidVideoError as e:
            _fail(session, g, order, f"invalid_video: {e}")
            return
        key = video_key(order.id)
    deps.save_video(key, data)
    g.video_s3_key = key
    g.status = "succeeded"
    g.finished_at = _now()
    g.error = None
    order.status = "fulfilled"
    # Сначала фиксируем результат и долг «отправить письмо», потом шлём: сбой почты
    # не теряет ни видео, ни письмо — его повторит диспетчер.
    # Письмо только покупателю: у админской проверки нет user_id.
    g.ready_mail_status = (
        "pending" if deps.notify is not None and order.user_id is not None else None
    )
    session.commit()
    _cleanup(deps, order)
    deliver_ready_mail(session, deps, g.id)


# Сколько раз пытаться отправить письмо «ролик готов», прежде чем сдаться.
READY_MAIL_ATTEMPTS = 8


def deliver_ready_mail(session: Repository, deps: Deps, generation_id: uuid.UUID) -> None:
    """Отправить письмо о готовом ролике. Повтор безопасен: строка блокируется на время отправки."""
    if deps.notify is None:
        return
    row = session.lock_ready_mail(generation_id)
    if row is None:
        return
    g, order = row
    try:
        deps.notify(order)
    except Exception:
        g.ready_mail_attempts += 1
        if g.ready_mail_attempts >= READY_MAIL_ATTEMPTS:
            g.ready_mail_status = "failed"
        log.exception("ready mail failed order=%s attempt=%s", order.id, g.ready_mail_attempts)
    else:
        g.ready_mail_status = "sent"
    session.commit()


def retry_ready_mail(session: Repository, deps: Deps) -> None:
    for generation_id in session.pending_ready_mail():
        deliver_ready_mail(session, deps, generation_id)


def _past_deadline(deps: Deps, order: Order) -> bool:
    paid = _aware(order.paid_at)
    return paid is not None and _now() - paid > deps.deadline


def process_order_videos(
    session: Repository,
    deps: Deps,
    *,
    model_catalog: ModelCatalog,
    prepare_images: Callable[..., tuple[bytes, ...]],
    probe_duration: Callable[[bytes], float],
) -> None:
    rows = session.active_order_videos()
    for g, _order in rows:
        process_one(
            session,
            deps,
            g.id,
            model_catalog=model_catalog,
            prepare_images=prepare_images,
            probe_duration=probe_duration,
        )


def process_one(
    session: Repository,
    deps: Deps,
    generation_id: uuid.UUID,
    *,
    model_catalog: ModelCatalog,
    prepare_images: Callable[..., tuple[bytes, ...]],
    probe_duration: Callable[[bytes], float],
) -> None:
    row = session.generation_order(generation_id)
    if row is None:
        return
    g, order = row
    if order.status not in ("generating", "needs_review"):
        return
    if g.status == "running":
        _poll(session, deps, g, order, probe_duration=probe_duration)
        if order.status == "failed":
            _cleanup(deps, order)
        return
    if g.status in ("submitting", "submission_unknown"):
        sent = _aware(g.submitted_at)
        if g.status == "submission_unknown" or not sent or _now() - sent >= SUBMISSION_TIMEOUT:
            _review(session, g, order, g.error or "submission_unknown")
        return
    if g.status != "queued":
        return
    if _past_deadline(deps, order):
        _fail(session, g, order, "queue_deadline")
    elif not stopped(session):
        _submit(
            session,
            deps,
            g,
            order,
            model_catalog=model_catalog,
            prepare_images=prepare_images,
            probe_duration=probe_duration,
        )
    if order.status == "failed":
        _cleanup(deps, order)


def _cleanup(deps: Deps, order: Order) -> None:
    if deps.cleanup_sources is not None:
        try:
            deps.cleanup_sources(order)
        except Exception:
            log.exception("source cleanup failed order=%s", order.id)


def tick(
    session: Repository,
    deps: Deps,
    *,
    model_catalog: ModelCatalog,
    prepare_images: Callable[..., tuple[bytes, ...]],
    probe_duration: Callable[[bytes], float],
) -> None:
    enqueue_paid(session, deps)
    process_order_videos(
        session,
        deps,
        model_catalog=model_catalog,
        prepare_images=prepare_images,
        probe_duration=probe_duration,
    )
    failed = session.failed_orders_with_sources()
    for order in failed:
        _cleanup(deps, order)
    retry_ready_mail(session, deps)
