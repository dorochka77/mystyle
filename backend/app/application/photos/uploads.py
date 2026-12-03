"""Загрузка файла браузером прямо в S3: подписанная форма и забор файла сервером."""

import uuid

from pydantic import BaseModel

from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.domain.errors import RejectedError
from app.domain.photos.validation import MAX_UPLOAD_BYTES, PhotoError, PhotoRejectedError


def upload_key(upload_id: uuid.UUID) -> str:
    return f"uploads/{upload_id}"


class UploadFormOut(BaseModel):
    upload_id: uuid.UUID
    url: str
    fields: dict[str, str]


def new_upload_form(storage: ObjectStorage) -> UploadFormOut:
    """Форма для загрузки браузером прямо в S3, минуя API; размер ограничивает сам S3.

    Незабранные файлы в uploads/ бакет удаляет сам через сутки (правило жизненного цикла).
    """
    upload_id = uuid.uuid4()
    url, fields = storage.upload_form(upload_key(upload_id), MAX_UPLOAD_BYTES)
    return UploadFormOut(upload_id=upload_id, url=url, fields=fields)


def take_upload(storage: ObjectStorage, upload_id: uuid.UUID) -> bytes:
    """Забирает загруженный файл и удаляет временный: тот же upload_id второй раз не сработает."""
    key = upload_key(upload_id)
    try:
        data = storage.get(key)
    except ObjectNotFoundError as e:
        raise RejectedError("photo_upload_missing") from e
    storage.delete(key)
    if len(data) > MAX_UPLOAD_BYTES:
        raise PhotoRejectedError(PhotoError.TOO_BIG_FILE)
    return data
