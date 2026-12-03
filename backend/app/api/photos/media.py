"""Signed media redirect: all authorization happens before this HTTP response."""

from datetime import UTC, datetime

from fastapi import Response
from fastapi.responses import RedirectResponse

from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.domain.errors import NotFoundError

_PUBLIC_TYPES = {
    "mp4": "video/mp4",
    "webm": "video/webm",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
}


def public_file(storage: ObjectStorage, key: str) -> Response:
    """Файл витрины по стабильному адресу, чтобы браузер мог его запомнить."""
    try:
        data = storage.get(key)
    except ObjectNotFoundError as error:
        raise NotFoundError("not_found") from error
    name = key.rsplit("/", 1)[-1]
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return Response(
        content=data,
        media_type=_PUBLIC_TYPES.get(suffix, "application/octet-stream"),
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


def redirect_to(
    storage: ObjectStorage,
    key: str,
    download_as: str | None = None,
    *,
    expires_at: datetime | None = None,
) -> Response:
    """302 на подписанную ссылку. Сам ответ не кешируем: ссылка короткоживущая."""
    ttl_seconds = int((expires_at - datetime.now(UTC)).total_seconds()) if expires_at else None
    if ttl_seconds is not None and ttl_seconds < 1:
        raise NotFoundError("not_found")
    return RedirectResponse(
        storage.url(key, download_as, ttl_seconds=ttl_seconds),
        status_code=302,
        headers={"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"},
    )
