"""Генерации Студии: ролик по шаблону Студии, без заказа и без оплаты.

Удачный прогон запечатывает черновик (в коде — draft) в готовый выключенный шаблон
(в коде — product) с точным рецептом прогона, а черновик удаляется. Неудачный прогон
шаблон не создаёт, черновик остаётся для правок.
Каждый прогон стоит денег, поэтому: свой суточный лимит, без повторов при сбое,
обрыв сети при отправке — честный сбой (задача могла создаться, повторно не платим).
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.catalog.seal import ExampleMedia, seal_product
from app.application.generation.catalog import ModelCatalog, selected_model
from app.application.generation.execution import validate_result, video_request
from app.application.generation.ports import Repository, TemplateRunLedger
from app.application.generation.service import _reference_url, is_photo, stopped
from app.domain.catalog.recipe import GenerationRecipe
from app.domain.errors import RejectedError, UnavailableError
from app.domain.generation.entities import TemplateRun
from app.domain.generation.execution import (
    InvalidVideoError,
    VideoBusyError,
    VideoProvider,
    VideoProviderError,
    VideoRejectedError,
)
from app.domain.generation.photo import extension, image_type

log = logging.getLogger(__name__)


@dataclass
class TemplateRunDeps:
    video: VideoProvider
    load: Callable[[str], bytes]
    save_video: Callable[[str, bytes], None]
    save_image: Callable[[str, bytes], None]
    # Кадр из готового видео — превью шаблона на витрине.
    extract_poster: Callable[[bytes], bytes]
    # Анимированное превью (GIF) для каталога; сбой превью не мешает публикации.
    save_preview: Callable[[str, bytes], None] | None = None
    max_parallel: int = 0
    delete_source: Callable[[str], None] | None = None
    cleanup_run: Callable[[TemplateRun], object] | None = None
    share_url: Callable[[str], str] | None = None
    # Обложка фото-шаблона из готовой картинки.
    photo_poster: Callable[[bytes], bytes] = lambda data: data


def _now() -> datetime:
    return datetime.now(UTC)


def video_key(run: TemplateRun) -> str:
    return f"sandbox/{run.id}/video.mp4"


def result_key(run: TemplateRun, data: bytes) -> str:
    kind = image_type(data)
    return f"sandbox/{run.id}/photo.{extension(kind)}" if kind else video_key(run)


def frame_key(run_id: object) -> str:
    return f"sandbox/{run_id}/frame.jpg"


def spent_today_kopecks(session: TemplateRunLedger) -> int:
    start = _now().replace(hour=0, minute=0, second=0, microsecond=0)
    total = session.template_run_cost_since(start)
    return int(total or 0)


def _finish(session: Repository, run: TemplateRun, status: str, error: str | None = None) -> None:
    run.status = status
    run.error = error[:300] if error else None
    run.finished_at = _now()
    session.commit()


def _collect(
    session: Repository,
    deps: TemplateRunDeps,
    run: TemplateRun,
    *,
    probe_duration: Callable[[bytes], float],
) -> None:
    assert run.provider_job_id is not None
    photo = is_photo(run.recipe_snapshot)
    try:
        data = deps.video.download(run.provider_job_id)
        if photo:
            if image_type(data) is None:
                raise InvalidVideoError("not_an_image")
        else:
            validate_result(data, run.duration_s, probe_duration)
    except VideoProviderError:
        return  # скачаем на следующем шаге
    except InvalidVideoError as e:
        _finish(session, run, "failed", f"invalid_video:{e}")
        return
    key = result_key(run, data)
    deps.save_video(key, data)
    run.video_s3_key = key
    _publish(session, deps, run, data)
    _finish(session, run, "succeeded")


def _publish(session: Repository, deps: TemplateRunDeps, run: TemplateRun, data: bytes) -> None:
    """Готовый шаблон из прогона: видео, кадр и снимок настроек на момент запуска."""
    snap = run.recipe_snapshot
    assert snap is not None
    card = snap["template"]
    assert isinstance(card, dict)
    generation = snap["generation"]
    assert isinstance(generation, dict)
    fields = snap["fields"]
    assert fields is None or isinstance(fields, list)
    inputs = snap["inputs"]
    product = seal_product(
        session,
        slug=str(card["slug"]),
        title=str(card["title"]),
        description=str(card["description"]),
        prompt=str(card["prompt"]),
        price_kopecks=int(card["price_kopecks"]),
        generation=generation,
        fields=fields,
        duration_s=run.duration_s,
        data=data,
        snapshot={
            "run_id": str(run.id),
            "provider": run.provider,
            "model": run.model,
            "resolution": run.resolution,
            "prompt": run.prompt,
            "inputs": inputs if isinstance(inputs, dict) else {},
            "source_prompt": card.get("source_prompt"),
        },
        media=ExampleMedia(
            save_file=deps.save_video,
            save_image=deps.save_image,
            extract_poster=deps.extract_poster,
            photo_poster=deps.photo_poster,
            save_preview=deps.save_preview,
        ),
        created_at=_now(),
    )
    run.product_id = product.id
    if run.template_id is not None:
        # Шаблон запечатан — черновик больше не нужен. Новый рецепт — через «Новый вариант».
        session.delete_template(run.template_id)
        run.template_id = None


def _submit(
    session: Repository,
    deps: TemplateRunDeps,
    run: TemplateRun,
    *,
    model_catalog: ModelCatalog,
    prepare_images: Callable[..., tuple[bytes, ...]],
    probe_duration: Callable[[bytes], float],
) -> None:
    if deps.video.name != run.provider:
        _finish(session, run, "needs_review", "provider_configuration_changed")
        return
    modern = bool(run.recipe_snapshot and run.recipe_snapshot.get("media_version") == 1)
    recipe = (
        GenerationRecipe.model_validate(run.recipe_snapshot["generation"])
        if run.recipe_snapshot
        else GenerationRecipe.model_validate({"model": run.model, "resolution": run.resolution})
    )
    bindings = session.run_bindings(run.id)
    if modern:
        try:
            selected_model(model_catalog, recipe.model).check(
                duration_s=run.duration_s,
                resolution=recipe.resolution,
                image_mode=recipe.image_mode,
                photo_count=len(bindings),
                reference_video=recipe.reference_video is not None,
                audio=recipe.audio,
            )
        except UnavailableError:
            return
        except RejectedError as error:
            _finish(session, run, "failed", error.code)
            return
    try:
        if modern:
            if [[key, str(identifier)] for key, identifier in bindings] != (
                run.recipe_snapshot or {}
            ).get("photos"):
                raise ValueError("media_snapshot_mismatch")
            photos = [session.get_photo(identifier) for _, identifier in bindings]
            if any(p is None or p.status == "purged" for p in photos):
                raise ValueError("photo_missing")
            images = prepare_images(
                [p.s3_key for p in photos if p is not None],
                deps.load,
                recipe.image_mode,
                recipe.kind,
            )
            image = None
        else:
            if run.frame_s3_key is None:
                raise ValueError("photo_missing")
            image, images = deps.load(run.frame_s3_key), ()
        reference_url = _reference_url(recipe, deps.share_url)
    except Exception as error:
        _finish(session, run, "failed", f"photo_unavailable:{type(error).__name__}")
        return
    req = video_request(
        prompt=run.prompt,
        recipe=recipe,
        image_jpeg=image,
        images_jpeg=images,
        reference_video_url=reference_url,
        duration_s=run.duration_s,
    )
    if not session.provider_available(run.provider, deps.max_parallel):
        session.commit()
        return
    claimed = session.claim_admin_run(run.id)
    session.commit()
    session.refresh(run)
    if claimed is None:
        return
    try:
        job = deps.video.submit(req)
    except VideoBusyError:
        run.status = "queued"
        session.commit()
        return
    except VideoRejectedError as e:
        _finish(session, run, "failed", f"rejected:{e}")
        return
    except VideoProviderError as e:
        # Задача могла создаться у провайдера, но id мы не знаем. Не повторяем: это двойная плата.
        _finish(session, run, "needs_review", f"submission_unknown:{e}")
        return
    run.cost_kopecks = max(run.cost_kopecks, job.cost_kopecks)
    run.status = "running"
    run.provider_job_id = job.id
    session.commit()
    if job.status == "completed":
        _poll(session, deps, run, probe_duration=probe_duration)


def _poll(
    session: Repository,
    deps: TemplateRunDeps,
    run: TemplateRun,
    *,
    probe_duration: Callable[[bytes], float],
) -> None:
    if deps.video.name != run.provider:
        return  # Keep the source and external job id until the configured adapter is restored.
    if run.provider_job_id is None:
        _finish(session, run, "needs_review", "submission_unknown")
        return
    try:
        job = deps.video.get(run.provider_job_id)
    except VideoProviderError:
        return
    run.cost_kopecks = max(run.cost_kopecks, job.cost_kopecks)
    session.commit()
    if job.status == "completed":
        _collect(session, deps, run, probe_duration=probe_duration)
    elif job.status in {"failed", "cancelled", "expired"}:
        _finish(session, run, "failed", job.error or job.status)


def tick(
    session: Repository,
    deps: TemplateRunDeps,
    *,
    model_catalog: ModelCatalog,
    prepare_images: Callable[..., tuple[bytes, ...]],
    probe_duration: Callable[[bytes], float],
) -> None:
    running = session.running_admin_runs()
    for run in running:
        _poll(session, deps, run, probe_duration=probe_duration)
        cleanup_source(session, deps, run)
    # Ограничений на число прогонов нет: каждый тик отправляет следующий из очереди.
    if stopped(session):
        return
    nxt = session.next_admin_run()
    if nxt is not None:
        _submit(
            session,
            deps,
            nxt,
            model_catalog=model_catalog,
            prepare_images=prepare_images,
            probe_duration=probe_duration,
        )
        cleanup_source(session, deps, nxt)


def process_one(
    session: Repository,
    deps: TemplateRunDeps,
    run_id: uuid.UUID,
    *,
    model_catalog: ModelCatalog,
    prepare_images: Callable[..., tuple[bytes, ...]],
    probe_duration: Callable[[bytes], float],
) -> None:
    run = session.get_templaterun(run_id)
    if run is None:
        return
    if run.status == "running":
        _poll(session, deps, run, probe_duration=probe_duration)
    elif run.status == "submitting":
        # Эта задача получила эксклюзивный замок после завершения/гибели отправлявшего worker.
        _finish(session, run, "needs_review", "submission_unknown")
    elif run.status == "queued" and not stopped(session):
        _submit(
            session,
            deps,
            run,
            model_catalog=model_catalog,
            prepare_images=prepare_images,
            probe_duration=probe_duration,
        )
    cleanup_source(session, deps, run)


def cleanup_source(session: Repository, deps: TemplateRunDeps, run: TemplateRun) -> None:
    if run.source_purged or run.status not in {"succeeded", "failed"}:
        return
    try:
        if deps.cleanup_run is not None:
            deps.cleanup_run(run)
            return
        if run.recipe_snapshot and run.recipe_snapshot.get("media_version") == 1:
            return  # requires the shared-use-aware cleanup adapter
        if deps.delete_source is None:
            return
        if run.frame_s3_key is not None:
            deps.delete_source(run.frame_s3_key)
        run.source_purged = True
        session.commit()
    except Exception:
        session.rollback()
        log.exception("administrative source cleanup failed run=%s", run.id)
