"""Ordered media persistence and one lock order for checkout, admin and retention."""

import uuid
from datetime import UTC, datetime

from app.application.photos.ports import PhotoSources
from app.domain.catalog.fields import MAX_PHOTO_BYTES
from app.domain.errors import NotFoundError, RejectedError
from app.domain.photos.drafts import owns
from app.domain.photos.entities import Photo
from app.domain.photos.status import is_ready
from app.domain.retention.policy import aware


def owned_sources(
    session: PhotoSources,
    bindings: list[tuple[str, uuid.UUID]],
    *,
    draft: str | None,
    user_id: uuid.UUID | None,
) -> list[Photo]:
    locked = session.lock_photos([identifier for _, identifier in bindings])
    result = []
    for _, identifier in bindings:
        photo = locked.get(identifier)
        if (
            photo is None
            or not is_ready(photo.status)
            or photo.size_bytes is None
            or aware(photo.expires_at) <= datetime.now(UTC)
            or not owns(photo.draft_token_hash, photo.user_id, draft, user_id)
        ):
            raise NotFoundError("photo_not_found")
        if user_id is not None and photo.user_id is None:
            photo.user_id = user_id
        result.append(photo)
    if sum(photo.size_bytes or 0 for photo in result) > MAX_PHOTO_BYTES:
        raise RejectedError("photos_too_large")
    return result
