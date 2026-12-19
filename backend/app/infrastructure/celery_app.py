"""Celery worker. Задачи подтверждаются после выполнения, чтобы пережить падение worker."""

import gc
import json
import logging
import os
import socket
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_process_init
from redis import Redis
from redis.exceptions import LockError

from app.application.auth.mail import Mail, MailError
from app.infrastructure.config import get_settings
from app.infrastructure.generation.catalog import video_models
from app.infrastructure.generation.images import prepare_images
from app.infrastructure.generation.media import probe_duration
from app.infrastructure.generation.repository import SqlRepository as OrderVideoRepository
from app.infrastructure.process_size import worker_concurrency
from app.infrastructure.retention.repository import SqlRepository as RetentionRepository

settings = get_settings()
log = logging.getLogger(__name__)

celery_app = Celery("videograph", broker=str(settings.redis_url), backend=None)
celery_app.conf.update(
    worker_concurrency=worker_concurrency(),
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Разбор идёт в своей очереди и своём процессе: он занимает воркер на минуты и держит модели.
    task_routes={
        "videograph.process_razbor": {"queue": "razbor"},
        "videograph.regenerate_razbor": {"queue": "razbor"},
        "videograph.draw_razbor_colors": {"queue": "razbor"},
        "videograph.backfill_makeup_maps": {"queue": "razbor"},
        "videograph.process_free_preview": {"queue": "razbor"},
    },
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    broker_connection_retry_on_startup=True,
    beat_schedule={
        # Сроки хранения из политики: фото без заказа и старые коды входа.
        "purge-expired": {"task": "videograph.purge_expired", "schedule": 3600.0},
        # Доставка заданий из БД в Redis; потерянное задание попадёт в очередь снова.
        "process-order-videos": {"task": "videograph.process_order_videos", "schedule": 15.0},
        "process-razbor": {"task": "videograph.process_razbor_queue", "schedule": 15.0},
        "process-photo-uploads": {"task": "videograph.enqueue_photo_uploads", "schedule": 15.0},
        "process-receipts": {"task": "videograph.process_receipts", "schedule": 30.0},
        # Подстраховка к ResultURL Robokassa: перечитываем ждущие платежи (боевой режим).
        "reconcile-payments": {"task": "videograph.reconcile_payments", "schedule": 30.0},
        # Вечерняя сводка воронки и бесплатных проб в 21:00 МСК (18:00 UTC).
        "daily-funnel-summary": {
            "task": "videograph.send_daily_funnel_summary",
            "schedule": crontab(hour=18, minute=0),
        },
        # backfill_previews и backfill_makeup_maps из расписания убраны 17.12: старые видео и
        # разборы давно обработаны, а пустой запуск раз в 2 минуты будил процесс разбора.
        # Обе задачи остаются для ручного запуска.
    },
)


@celery_app.task(name="videograph.ping")
def ping() -> str:
    return "pong"


@celery_app.task(name="videograph.purge_expired")
def purge_expired() -> list[int]:
    from app.application.retention.service import (
        purge,
        purge_free_previews,
        purge_orders,
        purge_razbor_results,
        purge_template_runs_sources,
    )
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.photos.s3 import get_storage

    storage = get_storage()
    with get_sessionmaker()() as session:
        photos, codes = purge(RetentionRepository(session), storage.delete)
        orders = purge_orders(RetentionRepository(session), storage.delete)
        template_run_sources = purge_template_runs_sources(
            RetentionRepository(session), storage.delete
        )
        razbors = purge_razbor_results(RetentionRepository(session), storage.delete)
        previews = purge_free_previews(RetentionRepository(session), storage.delete)
        return [photos, codes, orders, template_run_sources, razbors, previews]


@celery_app.task(name="videograph.process_order_videos")
def process_order_videos() -> int:
    """Диспетчер не ждёт моделей: один ID — одно независимое задание."""
    from sqlalchemy import case, select

    from app.application.generation.service import enqueue_paid, retry_ready_mail
    from app.infrastructure.generation.runner import build_deps
    from app.infrastructure.persistence.models import OrderVideo, TemplateRun
    from app.infrastructure.persistence.session import get_sessionmaker

    with get_sessionmaker()() as session:
        with job_lock("orders", "enqueue_paid", timeout=60) as acquired:
            if acquired:
                enqueue_paid(OrderVideoRepository(session), build_deps(session))
        # Письма «ролик готов», не ушедшие из-за сбоя почты.
        retry_ready_mail(OrderVideoRepository(session), build_deps(session))
        orders = session.scalars(
            select(OrderVideo.id)
            .where(OrderVideo.status.in_(("queued", "submitting", "running")))
            .order_by(
                case((OrderVideo.status == "running", 0), else_=1),
                OrderVideo.created_at,
                OrderVideo.id,
            )
        ).all()
        trials = session.scalars(
            select(TemplateRun.id)
            .where(TemplateRun.status.in_(("queued", "submitting", "running")))
            .order_by(
                case((TemplateRun.status == "running", 0), else_=1),
                TemplateRun.created_at,
                TemplateRun.id,
            )
        ).all()
    for gid in orders:
        process_generation.delay(str(gid))
    for rid in trials:
        process_template_run.delay(str(rid))
    return len(orders) + len(trials)


@celery_app.task(name="videograph.backfill_previews")
def backfill_previews() -> int:
    from sqlalchemy import select

    from app.application.catalog.service import preview_key_for
    from app.infrastructure.generation.media import InvalidVideoError, extract_preview
    from app.infrastructure.persistence.models import Product
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.photos.s3 import get_storage

    storage = get_storage()
    with get_sessionmaker()() as session:
        rows = session.execute(select(Product.poster_s3_key, Product.example_video_s3_key)).all()
    made = 0
    for poster, video in rows:
        if video.rsplit(".", 1)[-1].lower() not in {"mp4", "webm", "mov"}:
            continue
        key = preview_key_for(poster)
        if storage.exists(key):
            continue
        try:
            storage.put(key, extract_preview(storage.get(video)), "video/mp4")
            made += 1
        except (InvalidVideoError, OSError):
            continue
    return made


@celery_app.task(name="videograph.reconcile_payments")
def reconcile_payments() -> int:
    from app.application.orders.payments import reconcile_pending
    from app.infrastructure.orders.repository import SqlRepository as OrdersRepository
    from app.infrastructure.payments.factory import make_payment_provider
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.receipts.repository import SqlRepository as ReceiptsRepository

    with job_lock("payments", "reconcile") as acquired:
        if not acquired:
            return 0
        with get_sessionmaker()() as session:
            applied = reconcile_pending(
                OrdersRepository(session), make_payment_provider(), ReceiptsRepository(session)
            )
    if applied:
        start_paid.delay()
    return applied


@celery_app.task(name="videograph.process_receipts")
def process_receipts() -> int:
    """Register due NPD receipts, deliver email links, and annul after recorded refunds."""
    from app.application.receipts.readiness import ReceiptsReadiness
    from app.application.receipts.service import (
        enqueue_missing,
        enqueue_refund_cancellations,
        process_one,
    )
    from app.infrastructure.auth.mailer import get_smtp_mailer
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.receipts.nalog import NalogClient
    from app.infrastructure.receipts.repository import SqlRepository as ReceiptsRepository

    settings = get_settings()
    with get_sessionmaker()() as session:
        repo = ReceiptsRepository(session)
        enqueue_missing(repo)
        enqueue_refund_cancellations(repo)
        ids = repo.due_ids()
    processed = 0
    inn = settings.npd_inn
    password = settings.npd_password.get_secret_value() if settings.npd_password else None
    for receipt_id in ids:
        with job_lock("receipt", str(receipt_id)) as acquired:
            if not acquired:
                continue
            with get_sessionmaker()() as session:
                repo = ReceiptsRepository(session)
                gateway = NalogClient(
                    inn=inn,
                    password=password,
                    secret=settings.secret_key.get_secret_value(),
                    store=repo,
                )
                readiness = ReceiptsReadiness.from_settings(settings)
                if process_one(repo, gateway, get_smtp_mailer(), receipt_id, readiness=readiness):
                    processed += 1
    return processed


@contextmanager
def job_lock(
    kind: str, job_id: str, timeout: int = 240, heartbeat: int | None = None
) -> Iterator[bool]:
    # TTL больше жёсткого срока жизни задачи (180 с). Зависший процесс завершится раньше,
    # чем другой worker получит замок. Чужой замок никогда не снимаем.
    # heartbeat: короткий TTL, который живой процесс продлевает каждые heartbeat секунд.
    # Убитый процесс продлевать перестаёт, и замок освобождается за timeout секунд.
    lock = Redis.from_url(str(settings.redis_url)).lock(
        f"vg:{kind}:{job_id}",
        timeout=timeout,
        blocking=False,
        thread_local=heartbeat is None,
    )
    acquired = lock.acquire()
    stop = threading.Event()
    beat: threading.Thread | None = None
    if acquired and heartbeat is not None:

        def keep_alive() -> None:
            while not stop.wait(heartbeat):
                try:
                    lock.extend(timeout, replace_ttl=True)
                except Exception:
                    log.warning("lock heartbeat failed %s:%s", kind, job_id, exc_info=True)

        beat = threading.Thread(target=keep_alive, daemon=True)
        beat.start()
    try:
        yield acquired
    finally:
        stop.set()
        if beat is not None:
            beat.join(timeout=5)
        if acquired:
            with suppress(LockError):
                lock.release()


@celery_app.task(name="videograph.process_generation", time_limit=180, soft_time_limit=150)
def process_generation(generation_id: str) -> bool:
    from app.application.generation.service import process_one
    from app.infrastructure.generation.runner import build_deps
    from app.infrastructure.persistence.session import get_sessionmaker

    gid = uuid.UUID(generation_id)
    with job_lock("generation", str(gid)) as acquired:
        if not acquired:
            return False
        with get_sessionmaker()() as session:
            process_one(
                OrderVideoRepository(session),
                build_deps(session),
                gid,
                model_catalog=video_models,
                prepare_images=prepare_images,
                probe_duration=probe_duration,
            )
    return True


RAZBOR_STALE_MINUTES = 12
# Замок разбора живёт 90 с и продлевается живым процессом каждые 20 с.
RAZBOR_LOCK_TTL = 90
RAZBOR_LOCK_HEARTBEAT = 20
# Разбор в работе без замка дольше этого срока считаем брошенным: процесс умер.
RAZBOR_ORPHAN_SECONDS = 60
# Задача разбора уже отправлена воркеру: повторно не шлём, пока метка жива. Раньше планировщик
# каждые 15 с слал задачу на каждый отчёт в очереди, и за один разбор копилось до 10 пустых.
RAZBOR_SENT_TTL = 180


def _sent_key(rid: object) -> str:
    return f"vg:razbor-sent:{rid}"


def _owner_key() -> str:
    """Какой отчёт сейчас считает дочерний процесс этого контейнера и его pid."""
    return f"vg:razbor-owner:{socket.gethostname()}"


def _pid_alive(pid: int) -> bool:
    if pid == os.getpid():
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def recover_dead_razbor(redis: Redis | None = None) -> str | None:
    """Новый дочерний процесс воркера: если прошлый умер посреди разбора (OOM), продолжить сразу.

    Без этого замок умершего процесса жил ещё 90 с, а клиент смотрел на застывшие 42%.
    Замок снимаем только когда процесс-владелец точно мёртв: pid из того же контейнера.
    """
    redis = redis or Redis.from_url(str(settings.redis_url))
    raw = redis.get(_owner_key())
    if raw is None:
        return None
    rid, _, pid = (raw.decode() if isinstance(raw, bytes) else str(raw)).rpartition(":")
    if not rid or (pid.isdigit() and _pid_alive(int(pid))):
        return None
    redis.delete(f"vg:razbor:{rid}", _sent_key(rid), _owner_key())
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.razbor.repository import SqlRepository as RazborRepository

    with get_sessionmaker()() as session:
        repo = RazborRepository(session)
        repo.requeue_running(uuid.UUID(rid))
        repo.commit()
    dispatch_razbors([uuid.UUID(rid)], redis)
    log.warning("razbor %s: worker process died, requeued at once", rid)
    from app.infrastructure.alerts import safe_alert

    safe_alert(
        "⚠️ Процесс разбора упал (скорее всего, не хватило памяти). "
        f"Разбор сразу продолжен с сохранённого места.\nОтчёт {rid}",
        dedupe=f"razbor_worker_lost:{rid}:{pid}",
    )
    return rid


@worker_process_init.connect
def _on_child_start(**_: object) -> None:
    try:
        recover_dead_razbor()
    except Exception:
        log.warning("razbor recovery on worker start failed", exc_info=True)


def _requeue_orphans(repo: object) -> None:
    """Разбор, чей процесс умер, остаётся running без замка. Вернуть его в очередь сразу."""
    from datetime import UTC, datetime, timedelta

    redis = Redis.from_url(str(settings.redis_url))
    before = datetime.now(UTC) - timedelta(seconds=RAZBOR_ORPHAN_SECONDS)
    changed = False
    for rid in repo.running_report_ids(before):  # type: ignore[attr-defined]
        if not redis.exists(f"vg:razbor:{rid}"):
            repo.requeue_running(rid)  # type: ignore[attr-defined]
            redis.delete(_sent_key(rid))
            changed = True
            log.warning("razbor %s orphaned, requeued", rid)
    if changed:
        repo.commit()  # type: ignore[attr-defined]


def dispatch_razbors(ids: list[uuid.UUID], redis: Redis | None = None) -> int:
    """Отправить воркеру отчёты из очереди, кроме тех, что уже считаются или уже отправлены."""
    redis = redis or Redis.from_url(str(settings.redis_url))
    sent = 0
    for rid in ids:
        if redis.exists(f"vg:razbor:{rid}"):
            continue
        if not redis.set(_sent_key(rid), "1", nx=True, ex=RAZBOR_SENT_TTL):
            continue
        process_razbor.delay(str(rid))
        sent += 1
    return sent


@celery_app.task(name="videograph.process_razbor_queue")
def process_razbor_queue() -> int:
    """Доставка разборов из БД в Redis; завис после падения воркера, снова в очередь."""
    from datetime import UTC, datetime, timedelta

    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.razbor.repository import SqlRepository as RazborRepository

    with get_sessionmaker()() as session:
        repo = RazborRepository(session)
        repo.requeue_stale(datetime.now(UTC) - timedelta(minutes=RAZBOR_STALE_MINUTES))
        repo.commit()
        _requeue_orphans(repo)
        ids = repo.queued_report_ids()
        regen = repo.regen_report_ids()
        colors = repo.colors_report_ids()
    dispatch_razbors(ids)
    # Перегенерация, потерянная при падении воркера, подхватывается здесь же.
    for rid in regen:
        regenerate_razbor.delay(str(rid))
    # Оплаченная доплата «в других цветах» и набор, брошенный упавшим воркером.
    for rid in colors:
        draw_razbor_colors.delay(str(rid))
    return len(ids)


@celery_app.task(name="videograph.start_paid")
def start_paid() -> int:
    """Сразу после оплаты: заказ встаёт в очередь и уходит воркеру, не дожидаясь beat."""
    from app.application.generation.service import enqueue_paid
    from app.infrastructure.generation.runner import build_deps
    from app.infrastructure.persistence.session import get_sessionmaker

    with job_lock("orders", "enqueue_paid", timeout=60) as acquired:
        if acquired:
            with get_sessionmaker()() as session:
                enqueue_paid(OrderVideoRepository(session), build_deps(session))
    return int(process_razbor_queue())


RAZBOR_TASK_LIMIT_S = 600


@celery_app.task(
    name="videograph.process_razbor", time_limit=RAZBOR_TASK_LIMIT_S, soft_time_limit=540
)
def process_razbor(report_id: str) -> bool:
    from app.application.razbor.service import process_report
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.razbor.repository import SqlRepository as RazborRepository
    from app.infrastructure.razbor.runner import build_deps

    rid = uuid.UUID(report_id)
    redis = Redis.from_url(str(settings.redis_url))
    lock = job_lock("razbor", str(rid), timeout=RAZBOR_LOCK_TTL, heartbeat=RAZBOR_LOCK_HEARTBEAT)
    with lock as acquired:
        if not acquired:
            return False
        # Метка владельца: если этот процесс убьют, следующий снимет замок сразу.
        redis.set(_owner_key(), f"{rid}:{os.getpid()}", ex=RAZBOR_TASK_LIMIT_S)
        try:
            with get_sessionmaker()() as session:
                process_report(RazborRepository(session), build_deps(session), rid)
        except Exception as exc:
            from app.infrastructure.alerts import safe_alert

            safe_alert(
                f"⚠️ Разбор споткнулся, воркер попробует ещё раз\nОтчёт {rid}\n"
                f"Код: {type(exc).__name__}",
                dedupe=f"razbor_crash:{rid}",
                wait=True,
            )
            raise
        finally:
            redis.delete(_owner_key(), _sent_key(rid))
    return True


@celery_app.task(name="videograph.regenerate_razbor", time_limit=300, soft_time_limit=270)
def regenerate_razbor(report_id: str) -> bool:
    """Кнопка «Перегенерировать образ»: перерисовка картинок из очереди отчёта."""
    from app.application.razbor.service import regenerate_images
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.razbor.repository import SqlRepository as RazborRepository
    from app.infrastructure.razbor.runner import build_deps

    rid = uuid.UUID(report_id)
    with job_lock("razbor_regen", str(rid), timeout=330) as acquired:
        if not acquired:
            return False
        with get_sessionmaker()() as session:
            regenerate_images(RazborRepository(session), build_deps(session), rid)
    return True


@celery_app.task(name="videograph.backfill_makeup_maps", time_limit=300, soft_time_limit=270)
def backfill_makeup_maps() -> int:
    """Карты макияжа для старых разборов, пока их картинки ещё хранятся."""
    from app.application.razbor.service import backfill_makeup_maps as backfill
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.razbor.repository import SqlRepository as RazborRepository
    from app.infrastructure.razbor.runner import build_deps

    with job_lock("razbor_maps", "all", timeout=330) as acquired:
        if not acquired:
            return 0
        with get_sessionmaker()() as session:
            return backfill(RazborRepository(session), build_deps(session))


@celery_app.task(name="videograph.draw_razbor_colors", time_limit=300, soft_time_limit=270)
def draw_razbor_colors(report_id: str) -> bool:
    """Доплата «Образ в других цветах»: перекраска выбранного образа в оттенки набора."""
    from app.application.razbor.service import draw_color_sets
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.razbor.repository import SqlRepository as RazborRepository
    from app.infrastructure.razbor.runner import build_deps

    rid = uuid.UUID(report_id)
    with job_lock("razbor_colors", str(rid), timeout=330) as acquired:
        if not acquired:
            return False
        with get_sessionmaker()() as session:
            result = draw_color_sets(RazborRepository(session), build_deps(session), rid)
    if result.failed_orders:
        from app.infrastructure.alerts import safe_alert

        for oid in result.failed_orders:
            safe_alert(
                f"⚠️ Доплата «в других цветах» не дорисовалась, нужен возврат 99 ₽\nЗаказ {oid}",
                dedupe=f"razbor_colors_failed:{oid}",
                wait=True,
            )
    return True


@celery_app.task(name="videograph.process_template_run", time_limit=180, soft_time_limit=150)
def process_template_run(run_id: str) -> bool:
    from app.application.generation.template_runs import process_one
    from app.infrastructure.generation.runner import build_template_run_deps
    from app.infrastructure.persistence.session import get_sessionmaker

    rid = uuid.UUID(run_id)
    with job_lock("sandbox", str(rid)) as acquired:
        if not acquired:
            return False
        with get_sessionmaker()() as session:
            process_one(
                OrderVideoRepository(session),
                build_template_run_deps(session),
                rid,
                model_catalog=video_models,
                prepare_images=prepare_images,
                probe_duration=probe_duration,
            )
    return True


MAIL_TTL_SECONDS = 600


def enqueue_mail(mail: Mail) -> None:
    """Письмо кладётся в Redis, в очередь идёт только ключ — код входа не попадает в логи Celery."""
    payload = json.dumps(
        {"to": mail.to, "subject": mail.subject, "text": mail.text, "html": mail.html}
    )
    key = f"vg:mail:{uuid.uuid4()}"
    Redis.from_url(str(settings.redis_url)).setex(key, MAIL_TTL_SECONDS, payload)
    send_queued_mail.delay(key)


@celery_app.task(
    name="videograph.send_mail",
    autoretry_for=(MailError,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 8},
)
def send_queued_mail(key: str) -> None:
    from app.application.auth.mail import Mail, MailError
    from app.infrastructure.auth.mailer import get_smtp_mailer

    raw = Redis.from_url(str(settings.redis_url)).get(key)
    if not raw:
        return
    data = json.loads(raw)
    try:
        get_smtp_mailer().send(
            Mail(to=data["to"], subject=data["subject"], text=data["text"], html=data.get("html"))
        )
    except MailError:
        raise
    Redis.from_url(str(settings.redis_url)).delete(key)


# На стенде загрузку проверяет сам API. Свежее фото ещё может быть у него в работе,
# поэтому планировщик подхватывает только то, что висит в обработке дольше двух минут.
PHOTO_UPLOAD_STUCK_AFTER = timedelta(minutes=2)


@celery_app.task(name="videograph.enqueue_photo_uploads")
def enqueue_photo_uploads() -> int:
    """Подхватить подтверждение фото, если задача воркера потерялась."""
    from sqlalchemy import select

    from app.domain.photos.status import PROCESSING
    from app.infrastructure.persistence.models import Photo
    from app.infrastructure.persistence.session import get_sessionmaker

    cutoff = datetime.now(UTC) - PHOTO_UPLOAD_STUCK_AFTER
    with get_sessionmaker()() as session:
        ids = list(
            session.scalars(
                select(Photo.id).where(
                    Photo.status == PROCESSING,
                    Photo.created_at <= cutoff,
                )
            )
        )
    for photo_id in ids:
        process_photo_upload.delay(str(photo_id))
    return len(ids)


def _razbor_photo_refusal(jpeg: bytes) -> str | None:
    """Та же проверка лица, что при загрузке в API. Без платного вызова RouterAI."""
    from app.application.photos.service import face_refusal

    return face_refusal(jpeg)



def _record_photo_rejected(upload_id: uuid.UUID, reason: str) -> None:
    """Записать отказ проверки фото с причиной в воронку. Сбой записи не ломает задачу."""
    from app.application.funnel import service as funnel
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.photos.repo import SqlPhotoRepo

    try:
        with get_sessionmaker()() as session:
            photo = SqlPhotoRepo(session).get(upload_id)
            if photo is None:
                return
            v_hash = photo.visitor_hash or photo.draft_token_hash
            funnel.record(session, v_hash, funnel.PHOTO_REJECTED, reason=reason)
    except Exception:
        log.warning("photo rejected funnel record failed upload=%s", upload_id, exc_info=True)


def _alert_photo_result(upload_id: uuid.UUID) -> None:
    """Сообщить владельцу итог проверки, которую API уже не ждёт."""
    from app.domain.photos.status import CHECKED
    from app.infrastructure.alerts import safe_alert
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.photos.repo import SqlPhotoRepo

    try:
        with get_sessionmaker()() as session:
            photo = SqlPhotoRepo(session).get(upload_id)
        if photo is None:
            return
        if photo.status == CHECKED:
            result = "фото принято"
        elif photo.reject_code:
            from app.infrastructure.alerts import photo_reject_ru

            result = f"отказ: {photo_reject_ru(photo.reject_code)}"
        else:
            result = photo.status
        safe_alert(
            f"📷 Загрузил фото\nРезультат: {result}",
            dedupe=f"photo_upload:{upload_id}",
        )
    except Exception:
        log.exception("photo upload alert failed")


@celery_app.task(name="videograph.process_photo_upload", time_limit=180, soft_time_limit=150)
def process_photo_upload(upload_id: str) -> bool:
    from app.application.photos.service import (
        mark_checked,
        mark_failed,
        normalize_upload,
        store_normalized,
    )
    from app.application.photos.uploads import upload_key
    from app.domain.errors import RejectedError, TooLargeError
    from app.domain.photos.status import CHECKED, PROCESSING
    from app.infrastructure.config import get_settings
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.photos.repo import SqlPhotoRepo
    from app.infrastructure.photos.s3 import get_storage

    del get_settings
    pid = uuid.UUID(upload_id)
    started = time.monotonic()
    with job_lock("photo", str(pid)) as acquired:
        if not acquired:
            return False
        storage = get_storage()
        with get_sessionmaker()() as session:
            repo = SqlPhotoRepo(session)
            repo.lock_upload(pid)
            photo = repo.get(pid)
            if photo is None or photo.status != PROCESSING:
                return photo is not None and photo.status == CHECKED
            repo.commit()
        try:
            normalized = normalize_upload(storage, pid)
            log.info("photo upload %s normalized in %.1f s", pid, time.monotonic() - started)
            try:
                refusal = _razbor_photo_refusal(normalized.jpeg)
            except Exception:
                refusal = "check_failed"
            if refusal is not None:
                with get_sessionmaker()() as session:
                    mark_failed(SqlPhotoRepo(session), storage, pid, refusal)
                _record_photo_rejected(pid, refusal)
                _alert_photo_result(pid)
                log.info(
                    "photo upload %s rejected in %.1f s: %s",
                    pid,
                    time.monotonic() - started,
                    refusal,
                )
                return False
            key = store_normalized(storage, pid, normalized)
            log.info("photo upload %s stored in %.1f s", pid, time.monotonic() - started)
        except (TooLargeError, RejectedError) as e:
            with get_sessionmaker()() as session:
                mark_failed(SqlPhotoRepo(session), storage, pid, e.code)
            _record_photo_rejected(pid, e.code)
            _alert_photo_result(pid)
            return False
        with get_sessionmaker()() as session:
            mark_checked(SqlPhotoRepo(session), pid, normalized, key)
        storage.delete(upload_key(pid))
    _alert_photo_result(pid)
    log.info("photo upload %s checked in %.1f s", pid, time.monotonic() - started)
    return True


@celery_app.task(name="videograph.process_free_preview", time_limit=240, soft_time_limit=210)
def process_free_preview(preview_id: str) -> bool:
    """Генерация бесплатного мини-разбора: 1 образ с водяным знаком в очереди razbor."""
    from app.infrastructure.persistence.session import get_sessionmaker
    from app.infrastructure.razbor.preview_runner import run_free_preview

    pid = uuid.UUID(preview_id)
    with job_lock("free_preview", str(pid), timeout=240, heartbeat=30) as acquired:
        if not acquired:
            return False
        try:
            with get_sessionmaker()() as session:
                return run_free_preview(session, pid)
        finally:
            gc.collect()


@celery_app.task(name="videograph.send_daily_funnel_summary")
def send_daily_funnel_summary() -> str:
    """Вечерняя сводка воронки и бесплатных мини-разборов в Telegram (21:00 МСК)."""
    from app.application.funnel import service as funnel
    from app.infrastructure.alerts import daily_funnel_summary_text, safe_alert
    from app.infrastructure.config import get_settings
    from app.infrastructure.persistence.session import get_sessionmaker

    s = get_settings()
    now = datetime.now(UTC)
    day = funnel.moscow_day(now)
    with get_sessionmaker()() as session:
        text = daily_funnel_summary_text(
            session, now=now, budget_rub=s.free_preview_daily_budget_rub
        )
    safe_alert(text, dedupe=f"daily_funnel_summary:{day}", cooldown=86400)
    return text
