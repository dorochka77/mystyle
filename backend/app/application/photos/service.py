"""Сценарии работы с фото: принять загрузку, найти своё фото, отдать готовый кадр."""

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.application.config import AppConfig
from app.application.photos.ports import PhotoRepo
from app.application.photos.processor import PhotoProcessor
from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.application.photos.uploads import upload_key
from app.domain.errors import NotFoundError, RejectedError, TooLargeError
from app.domain.photos.crop import Crop, default_crop
from app.domain.photos.drafts import draft_token, owns, token_hash
from app.domain.photos.entities import Photo
from app.domain.photos.faces import Face
from app.domain.photos.frame import render_frame
from app.domain.photos.keys import frame_key, photo_key
from app.domain.photos.status import CHECKED, FAILED, PROCESSING, PURGED, is_ready
from app.domain.photos.validation import (
    MAX_UPLOAD_BYTES,
    NormalizedPhoto,
    PhotoError,
    PhotoRejectedError,
    describe_head,
    normalize,
)

log = logging.getLogger(__name__)


def photo_face(p: Photo) -> Face | None:
    if p.face_x is not None and p.face_y is not None and p.face_w and p.face_h:
        return Face(p.face_x, p.face_y, p.face_w, p.face_h, 1.0)
    return None


def photo_crop(p: Photo) -> Crop:
    """Кадр 9:16 считается автоматически по лицу, клиент его не двигает."""
    if p.width is None or p.height is None:
        raise NotFoundError("photo_not_found")
    return default_crop(p.width, p.height, photo_face(p))


def clean_photo(data: bytes) -> NormalizedPhoto:
    """Проверка файла: формат, размер, пиксели. На выходе чистый JPEG."""
    try:
        return normalize(data)
    except PhotoRejectedError as e:
        if e.code is PhotoError.TOO_BIG_FILE:
            raise TooLargeError(e.code.value) from e
        # Без содержимого фото: только начало файла, чтобы понять формат.
        log.warning(
            "photo rejected: %s, %d bytes, head=%s", e.code.value, len(data), describe_head(data)
        )
        raise RejectedError(e.code.value) from e


@dataclass(frozen=True)
class Accepted:
    photo: Photo
    draft: str


def _expired(photo: Photo) -> bool:
    expires = photo.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    return expires <= datetime.now(UTC)


def _reject(code: str) -> None:
    if code == PhotoError.TOO_BIG_FILE.value:
        raise TooLargeError(code)
    raise RejectedError(code)


def submit_upload(
    repo: PhotoRepo,
    storage: ObjectStorage,
    upload_id: uuid.UUID,
    user_id: uuid.UUID | None,
    draft: str | None,
    *,
    settings: AppConfig,
    processor: PhotoProcessor,
) -> Accepted:
    """API только регистрирует загрузку. Байты файла забирает воркер, не этот запрос."""
    repo.lock_upload(upload_id)
    token = draft_token(draft)
    existing = repo.get(upload_id)
    if existing is not None:
        if (
            not owns(existing.draft_token_hash, existing.user_id, draft, user_id)
            or existing.status == PURGED
            or _expired(existing)
        ):
            raise NotFoundError("photo_not_found")
        if existing.status == FAILED:
            _reject(existing.reject_code or PhotoError.BROKEN.value)
        return Accepted(existing, token)
    if not storage.exists(upload_key(upload_id)):
        raise RejectedError("photo_upload_missing")
    ttl = timedelta(hours=settings.photo_draft_ttl_hours)
    record = Photo(
        id=upload_id,
        draft_token_hash=token_hash(token),
        user_id=user_id,
        s3_key=None,
        width=None,
        height=None,
        size_bytes=None,
        status=PROCESSING,
        expires_at=datetime.now(UTC) + ttl,
    )
    repo.add(record)
    repo.commit()
    processor.submit(upload_id, repo, storage, settings)
    photo = repo.get(upload_id) or record
    if photo.status == FAILED:
        _reject(photo.reject_code or PhotoError.BROKEN.value)
    return Accepted(photo, token)


def normalize_upload(storage: ObjectStorage, upload_id: uuid.UUID) -> NormalizedPhoto:
    """Скачать и проверить файл. Вызывать вне сессии базы."""
    try:
        data = storage.get(upload_key(upload_id))
    except ObjectNotFoundError:
        # Исходник уже убрали, но чистый файл успели записать — доводим проверку.
        try:
            data = storage.get(photo_key(upload_id))
        except ObjectNotFoundError as e:
            raise RejectedError("photo_upload_missing") from e
    if len(data) > MAX_UPLOAD_BYTES:
        raise TooLargeError(PhotoError.TOO_BIG_FILE.value)
    return clean_photo(data)


def store_normalized(storage: ObjectStorage, upload_id: uuid.UUID, photo: NormalizedPhoto) -> str:
    """Пишем нормализованный файл. Исходник удаляем только после записи в БД."""
    key = photo_key(upload_id)
    storage.put(key, photo.jpeg, "image/jpeg")
    return key


def mark_checked(repo: PhotoRepo, upload_id: uuid.UUID, photo: NormalizedPhoto, key: str) -> Photo:
    repo.lock_upload(upload_id)
    record = repo.get(upload_id)
    if record is None:
        raise NotFoundError("photo_not_found")
    if record.status == CHECKED:
        return record
    record.s3_key = key
    record.width = photo.width
    record.height = photo.height
    record.size_bytes = len(photo.jpeg)
    record.status = CHECKED
    record.reject_code = None
    repo.commit()
    return record


def mark_failed(repo: PhotoRepo, storage: ObjectStorage, upload_id: uuid.UUID, code: str) -> None:
    repo.lock_upload(upload_id)
    record = repo.get(upload_id)
    if record is None or record.status == CHECKED:
        return
    record.status = FAILED
    record.reject_code = code
    repo.commit()
    storage.delete(upload_key(upload_id))


def face_refusal(jpeg: bytes) -> str | None:
    """Проверка лица при загрузке фото, до оплаты.

    Сначала бесплатные замеры: лицо, резкость, свет. Если они прошли, та же
    нейронка, что определяет пол в разборе, смотрит пол. Мужское фото: отказ
    ``male_photo``. Если пол определить не удалось, фото тоже не принимаем: ``gender_unknown``.
    """
    from app.infrastructure.config import get_settings
    from app.infrastructure.razbor.engine_adapter import RazborEngine

    started = time.monotonic()
    try:
        reason = RazborEngine("").check(jpeg)
    except Exception:
        log.exception("face check failed")
        from app.infrastructure.alerts import safe_alert

        safe_alert("⚠️ Проверка фото на загрузке упала\nКод: check_failed", dedupe="check_failed")
        return "check_failed"
    local_s = time.monotonic() - started
    if reason is not None:
        log.info("face check local %.1f s, refused %s", local_s, reason)
        return reason
    settings = get_settings()
    key = settings.routerai_api_key.get_secret_value() if settings.routerai_api_key else ""
    if not key:
        log.warning("gender check skipped: no routerai key")
        return None
    try:
        gender_started = time.monotonic()
        verdict = RazborEngine(key).male_refusal(jpeg)
        log.info(
            "face check local %.1f s, gender %.1f s, verdict %s",
            local_s,
            time.monotonic() - gender_started,
            verdict or "ok",
        )
        if verdict == "gender_unknown":
            from app.infrastructure.alerts import safe_alert

            safe_alert(
                "⚠️ Нейронка не определила пол, фото клиентки отклонено\nКод: gender_unknown",
                dedupe="gender_unknown_answer",
            )
        return verdict
    except Exception:
        log.exception("gender check failed")
        from app.infrastructure.alerts import safe_alert

        safe_alert(
            "⚠️ Нейронка пола не ответила, фото клиентки отклонено. Проверь баланс RouterAI\n"
            "Код: gender_unknown",
            dedupe="gender_unknown",
        )
        return "gender_unknown"


def process_accepted_upload(
    repo: PhotoRepo,
    storage: ObjectStorage,
    upload_id: uuid.UUID,
    settings: AppConfig,
) -> Photo | None:
    """Нормализация уже зарегистрированной загрузки. Для тестов — в том же процессе."""
    del settings
    repo.lock_upload(upload_id)
    record = repo.get(upload_id)
    if record is None or record.status == CHECKED:
        return record
    if record.status not in (PROCESSING, FAILED):
        return record
    repo.commit()
    try:
        normalized = normalize_upload(storage, upload_id)
        refusal = face_refusal(normalized.jpeg)
        if refusal is not None:
            mark_failed(repo, storage, upload_id, refusal)
            return repo.get(upload_id)
        key = store_normalized(storage, upload_id, normalized)
        record = mark_checked(repo, upload_id, normalized, key)
        storage.delete(upload_key(upload_id))
        return record
    except (TooLargeError, RejectedError) as e:
        mark_failed(repo, storage, upload_id, e.code)
        raise


def owned_photo(
    repo: PhotoRepo,
    photo_id: uuid.UUID,
    draft: str | None,
    user: uuid.UUID | None,
    *,
    ready: bool = False,
) -> Photo:
    photo = repo.get(photo_id)
    # Чужое и несуществующее фото неотличимы: одинаковый 404.
    if (
        photo is None
        or not owns(photo.draft_token_hash, photo.user_id, draft, user)
        or photo.status == PURGED
        or _expired(photo)
        or (ready and not is_ready(photo.status))
    ):
        raise NotFoundError("photo_not_found")
    return photo


def ready_frame(storage: ObjectStorage, photo: Photo) -> str:
    """New generic inputs preview the actual normalized source, not a forced crop."""
    if photo.s3_key is None or not is_ready(photo.status):
        raise NotFoundError("photo_not_found")
    if photo.face_x is None:
        return photo.s3_key
    key = frame_key(photo.id)
    if not storage.exists(key):
        try:
            data = storage.get(photo.s3_key)
        except ObjectNotFoundError as e:
            raise NotFoundError("photo_not_found") from e
        storage.put(key, render_frame(data, photo_crop(photo)), "image/jpeg")
    return key
