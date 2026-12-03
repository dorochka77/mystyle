"""Ключи файлов фото в S3."""

import uuid


def photo_key(photo_id: uuid.UUID) -> str:
    return f"photos/{photo_id}.jpg"


def frame_key(photo_id: uuid.UUID) -> str:
    """Готовый кадр 9:16, который видит клиент и получает генерация."""
    return f"photos/{photo_id}.frame.jpg"
