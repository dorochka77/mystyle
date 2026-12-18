"""Загрузка файла браузером прямо в S3: подписанная форма и забор файла сервером."""

import contextlib
import uuid

from pydantic import BaseModel

from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.domain.errors import RejectedError, TooLargeError
from app.domain.photos.validation import MAX_UPLOAD_BYTES, PhotoError, PhotoRejectedError

CHUNK_SIZE_BYTES = 256 * 1024
MAX_CHUNK_BYTES = 1024 * 1024
MAX_UPLOAD_CHUNKS = 128


def upload_key(upload_id: uuid.UUID) -> str:
    return f"uploads/{upload_id}"


def chunk_key(upload_id: uuid.UUID, chunk_index: int) -> str:
    return f"uploads/{upload_id}.part.{chunk_index:04d}"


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


def _validate_chunk_bounds(total_chunks: int, chunk_index: int | None = None) -> None:
    if total_chunks < 1 or total_chunks > MAX_UPLOAD_CHUNKS:
        raise RejectedError("photo_chunk_invalid")
    if chunk_index is not None and (chunk_index < 0 or chunk_index >= total_chunks):
        raise RejectedError("photo_chunk_invalid")


def store_upload_chunk(
    storage: ObjectStorage,
    upload_id: uuid.UUID,
    chunk_index: int,
    total_chunks: int,
    data: bytes,
) -> None:
    """Сохраняет один фрагмент файла для докачки на медленной или нестабильной связи."""
    _validate_chunk_bounds(total_chunks, chunk_index)
    if not data:
        raise RejectedError(PhotoError.EMPTY.value)
    if len(data) > MAX_CHUNK_BYTES:
        raise TooLargeError(PhotoError.TOO_BIG_FILE.value)
    if storage.exists(upload_key(upload_id)):
        return
    storage.put(chunk_key(upload_id, chunk_index), data, "application/octet-stream")


def received_upload_chunks(
    storage: ObjectStorage, upload_id: uuid.UUID, total_chunks: int
) -> list[int]:
    """Возвращает индексы уже загруженных фрагментов, чтобы клиент мог продолжить с места обрыва."""
    _validate_chunk_bounds(total_chunks)
    if storage.exists(upload_key(upload_id)):
        return list(range(total_chunks))
    return [i for i in range(total_chunks) if storage.exists(chunk_key(upload_id, i))]


def _cleanup_chunks(storage: ObjectStorage, upload_id: uuid.UUID, total_chunks: int) -> None:
    for i in range(total_chunks):
        with contextlib.suppress(ObjectNotFoundError):
            storage.delete(chunk_key(upload_id, i))


def assemble_upload_chunks(
    storage: ObjectStorage,
    upload_id: uuid.UUID,
    total_chunks: int,
    content_type: str | None,
) -> None:
    """Собирает все фрагменты в единый файл uploads/{upload_id} и удаляет временные части."""
    _validate_chunk_bounds(total_chunks)
    if storage.exists(upload_key(upload_id)):
        _cleanup_chunks(storage, upload_id, total_chunks)
        return
    buf = bytearray()
    for i in range(total_chunks):
        try:
            part = storage.get(chunk_key(upload_id, i))
        except ObjectNotFoundError as e:
            raise RejectedError("photo_chunks_incomplete") from e
        buf.extend(part)
        if len(buf) > MAX_UPLOAD_BYTES:
            _cleanup_chunks(storage, upload_id, total_chunks)
            raise TooLargeError(PhotoError.TOO_BIG_FILE.value)
    store_upload(storage, upload_id, bytes(buf), content_type)
    _cleanup_chunks(storage, upload_id, total_chunks)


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
