"""Загрузка файла браузером прямо в S3: подписанная форма и забор файла сервером."""

import uuid

from pydantic import BaseModel

from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.domain.errors import RejectedError, TooLargeError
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


def store_upload(
    storage: ObjectStorage, upload_id: uuid.UUID, data: bytes, content_type: str | None
) -> None:
    """Запасной путь: файл пришёл через API, кладём его туда же, куда его кладёт браузер.

    Дальше всё как обычно: подтверждение POST /api/photos и проверка воркером.
    Если прямая загрузка всё-таки дошла до хранилища, ничего не перезаписываем.
    """
    if not data:
        raise RejectedError(PhotoError.EMPTY.value)
    if len(data) > MAX_UPLOAD_BYTES:
        raise TooLargeError(PhotoError.TOO_BIG_FILE.value)
    key = upload_key(upload_id)
    if storage.exists(key):
        return
    storage.put(key, data, (content_type or "application/octet-stream")[:100])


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
