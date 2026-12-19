"""Бесплатный мини-разбор до оплаты: текст, палитра, 1 образ с водяным знаком и защита от абуза."""

import hashlib
import logging
import math
import secrets
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol, TypeGuard

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.application.config import AppConfig
from app.application.funnel import service as funnel
from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.application.razbor.service import Analysis, Drawn
from app.domain.photos.entities import Photo as PhotoRecord
from app.infrastructure.alerts import safe_alert
from app.infrastructure.persistence.models import FreePreview, Photo

log = logging.getLogger(__name__)

DEVICE_COOKIE = "vg_fp_dev"
DEVICE_COOKIE_MAX_AGE = 365 * 24 * 3600

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"
STATUS_LIMITED = "limited"

LIMIT_DISABLED = "disabled"
LIMIT_DEVICE = "device_limit"
LIMIT_IP = "ip_rate_limit"
LIMIT_DAILY_BUDGET = "daily_budget"
LIMIT_FACE_DUPLICATE = "face_duplicate"

# Сколько дней сравниваем эмбеддинги SFace на дубликат лица.
FACE_DEDUPE_DAYS = 30

# Если мини-разбор висит в queued/running дольше 5 минут — считаем его зависшим.
STALE_PREVIEW_SECONDS = 300
# Запасная стоимость одного анализа (Qwen) в копейках, если провайдер не вернул точную цену.
PREVIEW_ANALYZE_COST_KOPECKS = 70


class FreePreviewProcessor(Protocol):
    def submit(self, preview_id: uuid.UUID) -> None: ...


def valid_device_token(token: str | None) -> TypeGuard[str]:
    return token is not None and 20 <= len(token) <= 100


def device_token(current: str | None) -> str:
    return current if valid_device_token(current) else secrets.token_urlsafe(32)


def hash_value(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def preview_image_key(preview_id: uuid.UUID) -> str:
    return f"free-previews/{preview_id}/look_wm.jpg"


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _record_funnel_safe(
    session: Session, visitor_hash: str, step: str, *, reason: str | None = None
) -> None:
    try:
        funnel.record(session, visitor_hash, step, reason=reason)
    except Exception:
        session.rollback()
        log.warning("funnel record failed step=%s", step, exc_info=True)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _is_stale(row: FreePreview, now: datetime) -> bool:
    if row.status not in (STATUS_QUEUED, STATUS_RUNNING):
        return False
    return (_as_utc(now) - _as_utc(row.created_at)) >= timedelta(seconds=STALE_PREVIEW_SECONDS)


def _expire_if_stale(session: Session, row: FreePreview, now: datetime) -> bool:
    """Закрыть зависший мини-разбор (>5 мин): с текстом переводим в succeeded, без текста — в failed."""
    if not _is_stale(row, now):
        return False
    if isinstance(row.report, dict):
        row.status = STATUS_SUCCEEDED
        row.image_key = None
        row.error_code = "draw_timeout"
        if row.cost_kopecks <= 0:
            row.cost_kopecks = PREVIEW_ANALYZE_COST_KOPECKS
        row.finished_at = now
    else:
        row.status = STATUS_FAILED
        row.error_code = "preview_timeout"
        row.cost_kopecks = 0
        row.finished_at = now
    session.commit()
    return True


def _expire_stale_for_device(session: Session, device_hash: str, now: datetime) -> None:
    pending = session.scalars(
        select(FreePreview).where(
            FreePreview.device_hash == device_hash,
            FreePreview.status.in_((STATUS_QUEUED, STATUS_RUNNING)),
        )
    ).all()
    for item in pending:
        _expire_if_stale(session, item, now)


def _check_limits(
    session: Session,
    *,
    device_hash: str,
    ip_hash: str,
    day: str,
    settings: AppConfig,
    now: datetime,
) -> str | None:
    if not settings.free_preview_enabled:
        return LIMIT_DISABLED

    _expire_stale_for_device(session, device_hash, now)
    stale_cutoff = now - timedelta(seconds=STALE_PREVIEW_SECONDS)
    active_status = or_(
        FreePreview.status == STATUS_SUCCEEDED,
        and_(
            FreePreview.status.in_((STATUS_QUEUED, STATUS_RUNNING)),
            FreePreview.created_at > stale_cutoff,
        ),
    )

    # 1. Один бесплатный мини-разбор на устройство (HttpOnly cookie).
    # Протухшие и упавшие без результата записи не сжигают попытку устройства.
    used_device = session.scalar(
        select(FreePreview.id)
        .where(
            FreePreview.device_hash == device_hash,
            active_status,
        )
        .limit(1)
    )
    if used_device is not None:
        return LIMIT_DEVICE

    # 2. Дневной лимит по IP (по московским суткам).
    ip_count = int(
        session.scalar(
            select(func.count())
            .select_from(FreePreview)
            .where(
                FreePreview.ip_hash == ip_hash,
                FreePreview.day == day,
                active_status,
            )
        )
        or 0
    )
    if ip_count >= settings.free_preview_ip_per_day:
        return LIMIT_IP

    # 3. Дневной потолок трат на бесплатные пробы (по московским суткам).
    budget_kopecks = settings.free_preview_daily_budget_rub * 100
    spent_kopecks = int(
        session.scalar(
            select(func.coalesce(func.sum(FreePreview.cost_kopecks), 0)).where(
                FreePreview.day == day,
                or_(
                    active_status,
                    and_(FreePreview.status == STATUS_FAILED, FreePreview.cost_kopecks > 0),
                ),
            )
        )
        or 0
    )
    if spent_kopecks + settings.free_preview_cost_kopecks > budget_kopecks:
        return LIMIT_DAILY_BUDGET

    return None


def request_preview(
    session: Session,
    photo: PhotoRecord,
    *,
    visitor_hash: str,
    device_hash: str,
    ip_hash: str,
    settings: AppConfig,
    now: datetime | None = None,
) -> tuple[FreePreview, bool]:
    """Создать или вернуть существующий бесплатный мини-разбор для фото.

    Возвращает (запись, нужно_ли_ставить_в_очередь).
    При срабатывании лимита не бросает 500/429, а возвращает запись со статусом limited.
    """
    now = now or datetime.now(UTC)
    existing = session.scalar(select(FreePreview).where(FreePreview.photo_id == photo.id))
    if existing is not None:
        _expire_if_stale(session, existing, now)
        return existing, False

    day = funnel.moscow_day(now)
    limit_reason = _check_limits(
        session,
        device_hash=device_hash,
        ip_hash=ip_hash,
        day=day,
        settings=settings,
        now=now,
    )
    if limit_reason is not None:
        row = FreePreview(
            id=uuid.uuid4(),
            photo_id=photo.id,
            draft_token_hash=photo.draft_token_hash,
            visitor_hash=visitor_hash,
            device_hash=device_hash,
            ip_hash=ip_hash,
            day=day,
            status=STATUS_LIMITED,
            limit_reason=limit_reason,
            cost_kopecks=0,
            created_at=now,
            finished_at=now,
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        _record_funnel_safe(
            session, visitor_hash, funnel.FREE_PREVIEW_LIMITED, reason=limit_reason
        )
        if limit_reason == LIMIT_DAILY_BUDGET:
            safe_alert(
                f"🛑 Дневной лимит бесплатных проб ({settings.free_preview_daily_budget_rub} ₽) исчерпан.\n"
                "Новые пробы выключены до завтра по МСК.",
                dedupe=f"free_preview_daily_budget:{day}",
                cooldown=86400,
            )
        return row, False

    row = FreePreview(
        id=uuid.uuid4(),
        photo_id=photo.id,
        draft_token_hash=photo.draft_token_hash,
        visitor_hash=visitor_hash,
        device_hash=device_hash,
        ip_hash=ip_hash,
        day=day,
        status=STATUS_QUEUED,
        cost_kopecks=settings.free_preview_cost_kopecks,
        created_at=now,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    _record_funnel_safe(session, visitor_hash, funnel.FREE_PREVIEW_STARTED)
    return row, True


def get_preview_for_photo(
    session: Session, photo_id: uuid.UUID, *, now: datetime | None = None
) -> FreePreview | None:
    row = session.scalar(select(FreePreview).where(FreePreview.photo_id == photo_id))
    if row is not None:
        _expire_if_stale(session, row, now or datetime.now(UTC))
    return row


def extract_mini_report(report: dict[str, object]) -> dict[str, object]:
    """Оставляем только данные бесплатного мини-разбора: форма, цветотип, палитра и 1 образ."""
    face_raw = report.get("face_shape")
    face = face_raw if isinstance(face_raw, dict) else {}
    color_raw = report.get("color_type")
    color = color_raw if isinstance(color_raw, dict) else {}
    palette_raw = color.get("palette")
    palette: list[dict[str, str]] = []
    if isinstance(palette_raw, list):
        for item in palette_raw[:6]:
            if isinstance(item, dict) and item.get("hex"):
                palette.append(
                    {
                        "name": str(item.get("name_ru") or item.get("name") or ""),
                        "hex": str(item["hex"]),
                    }
                )

    looks_raw = report.get("looks")
    first_look: dict[str, object] | None = None
    if isinstance(looks_raw, list) and looks_raw and isinstance(looks_raw[0], dict):
        l0 = looks_raw[0]
        cut = l0.get("cut") if isinstance(l0.get("cut"), dict) else {}
        shade = l0.get("shade") if isinstance(l0.get("shade"), dict) else {}
        tech = l0.get("technique") if isinstance(l0.get("technique"), dict) else {}
        first_look = {
            "cut_name": str(cut.get("name") or ""),
            "cut_description": str(cut.get("description") or cut.get("why") or ""),
            "shade_name": str(shade.get("name") or ""),
            "shade_hex": str(shade["hex"]) if shade.get("hex") else None,
            "technique_name": str(tech["name"]) if tech.get("name") else None,
        }

    return {
        "face_shape_name": str(face.get("name") or ""),
        "face_shape_note": str(face.get("signs") or face.get("note") or ""),
        "color_type_name": str(color.get("name") or ""),
        "color_type_signs": str(color.get("signs") or ""),
        "summary": str(report.get("summary") or ""),
        "palette": palette,
        "look": first_look,
    }


def _find_duplicate_face(
    session: Session,
    preview_id: uuid.UUID,
    embedding: list[float],
    *,
    threshold: float,
    now: datetime,
) -> bool:
    cutoff = now - timedelta(days=FACE_DEDUPE_DAYS)
    rows = session.scalars(
        select(FreePreview.face_embedding).where(
            FreePreview.id != preview_id,
            FreePreview.status == STATUS_SUCCEEDED,
            FreePreview.face_embedding.is_not(None),
            FreePreview.created_at >= cutoff,
        )
    ).all()
    for other in rows:
        if isinstance(other, list) and other:
            sim = cosine_similarity(embedding, [float(v) for v in other])
            if sim >= threshold:
                return True
    return False


def execute_preview(
    session: Session,
    preview_id: uuid.UUID,
    *,
    storage: ObjectStorage,
    analyze_fn: Callable[[bytes], Analysis],
    draw_fn: Callable[[bytes, str], Drawn],
    face_vec_fn: Callable[[bytes], list[float] | None],
    watermark_fn: Callable[[bytes], bytes],
    settings: AppConfig,
    now: datetime | None = None,
) -> bool:
    """Выполнить генерацию бесплатного мини-разбора: проверка дубликата лица + анализ + 1 образ + водяной знак."""
    row = session.get(FreePreview, preview_id)
    if row is None or row.status not in (STATUS_QUEUED, STATUS_RUNNING):
        return row is not None and row.status == STATUS_SUCCEEDED

    row.status = STATUS_RUNNING
    session.commit()

    now = now or datetime.now(UTC)
    photo = session.get(Photo, row.photo_id)
    if photo is None or not photo.s3_key:
        row.status = STATUS_FAILED
        row.error_code = "photo_missing"
        row.cost_kopecks = 0
        row.finished_at = now
        session.commit()
        return False

    try:
        photo_bytes = storage.get(photo.s3_key)
    except ObjectNotFoundError:
        row.status = STATUS_FAILED
        row.error_code = "photo_missing"
        row.cost_kopecks = 0
        row.finished_at = now
        session.commit()
        return False

    try:
        # Проверка дубликата лица по SFace ДО платных вызовов анализа и рисования.
        vec = face_vec_fn(photo_bytes)
        if vec is not None:
            rounded = [round(float(v), 4) for v in vec]
            if _find_duplicate_face(
                session,
                row.id,
                rounded,
                threshold=settings.free_preview_face_similarity,
                now=now,
            ):
                row.status = STATUS_LIMITED
                row.limit_reason = LIMIT_FACE_DUPLICATE
                row.cost_kopecks = 0
                row.finished_at = now
                session.commit()
                _record_funnel_safe(
                    session,
                    row.visitor_hash,
                    funnel.FREE_PREVIEW_LIMITED,
                    reason=LIMIT_FACE_DUPLICATE,
                )
                return False
        else:
            rounded = None

        analysis = analyze_fn(photo_bytes)
        mini = extract_mini_report(analysis.report)
        analyze_cost = int(analysis.cost_kopecks or 0) or PREVIEW_ANALYZE_COST_KOPECKS
        total_cost = analyze_cost

        # Поэтапный показ: коммитим текст, палитру и фактическую цену анализа сразу (~10 с),
        # пока RouterAI дорисовывает первый образ (status остаётся running, image_key=None).
        row.report = mini
        row.face_embedding = rounded
        row.cost_kopecks = analyze_cost
        session.commit()

        image_key: str | None = None
        if analysis.jobs:
            try:
                drawn = draw_fn(photo_bytes, analysis.jobs[0].prompt)
                total_cost = analyze_cost + int(drawn.cost_kopecks or 0)
                watermarked = watermark_fn(drawn.data)
                image_key = preview_image_key(row.id)
                storage.put(image_key, watermarked, "image/jpeg")
            except Exception:
                log.exception("free preview draw failed id=%s", preview_id)
                row.status = STATUS_SUCCEEDED
                row.image_key = None
                row.error_code = "draw_failed"
                row.cost_kopecks = analyze_cost
                row.finished_at = datetime.now(UTC)
                session.commit()
                _record_funnel_safe(session, row.visitor_hash, funnel.FREE_PREVIEW_READY)
                safe_alert(
                    "⚠️ Сбой рисования образа в бесплатном мини-разборе (текст сохранён)\n"
                    "Код: draw_failed",
                    dedupe="free_preview_failed",
                    wait=True,
                )
                return True

        row.status = STATUS_SUCCEEDED
        row.image_key = image_key
        row.cost_kopecks = total_cost if total_cost > 0 else settings.free_preview_cost_kopecks
        row.finished_at = datetime.now(UTC)
        session.commit()
        _record_funnel_safe(session, row.visitor_hash, funnel.FREE_PREVIEW_READY)
        face_name = str(mini.get("face_shape_name") or "—")
        color_name = str(mini.get("color_type_name") or "—")
        cost_rub = row.cost_kopecks / 100
        safe_alert(
            f"✨ Готов бесплатный мини-разбор\n"
            f"Форма лица: {face_name}\n"
            f"Цветотип: {color_name}\n"
            f"Стоимость: ~{cost_rub:.1f} ₽",
            wait=True,
        )
        return True
    except Exception:
        log.exception("free preview failed id=%s", preview_id)
        session.rollback()
        failed_row = session.get(FreePreview, preview_id)
        if failed_row is not None:
            failed_row.status = STATUS_FAILED
            failed_row.error_code = "preview_failed"
            failed_row.cost_kopecks = 0
            failed_row.finished_at = datetime.now(UTC)
            session.commit()
        safe_alert(
            "⚠️ Сбой генерации бесплатного мини-разбора\nКод: preview_failed",
            dedupe="free_preview_failed",
            wait=True,
        )
        return False


def build_result_payload(row: FreePreview, photo_id: uuid.UUID) -> dict[str, Any] | None:
    if row.status not in (STATUS_RUNNING, STATUS_SUCCEEDED) or not isinstance(row.report, dict):
        return None
    r = row.report
    return {
        "face_shape_name": str(r.get("face_shape_name") or ""),
        "face_shape_note": str(r.get("face_shape_note") or ""),
        "color_type_name": str(r.get("color_type_name") or ""),
        "color_type_signs": str(r.get("color_type_signs") or ""),
        "summary": str(r.get("summary") or ""),
        "palette": list(r.get("palette") or []) if isinstance(r.get("palette"), list) else [],
        "look": r.get("look") if isinstance(r.get("look"), dict) else None,
        "image_url": (
            f"/api/photos/{photo_id}/free-preview/image"
            if row.status == STATUS_SUCCEEDED and row.image_key
            else None
        ),
    }
