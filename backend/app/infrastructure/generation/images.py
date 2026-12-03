"""Одна и та же подготовка фото для примера Студии и для покупки.

В режиме первого кадра снимок вписывается в холст ролика (9:16) или фото-товара (3:4)
целиком, без обрезки. Пустые края заливаются размытой и затемнённой копией этого же
фото, чтобы модель не анимировала чёрные поля и не дорисовывала людей в пустоте.
В режиме референса фото уходит как есть после обычной нормализации при загрузке.
"""

from collections.abc import Callable

from app.domain.catalog.fields import MAX_PHOTO_BYTES, MAX_PHOTOS
from app.domain.errors import RejectedError
from app.domain.photos.frame import fit_first_frame, frame_size


def prepare_images(
    keys: list[str],
    load: Callable[[str], bytes],
    image_mode: str,
    kind: str = "video",
) -> tuple[bytes, ...]:
    if len(keys) > MAX_PHOTOS or (image_mode == "first_frame" and len(keys) > 2):
        raise RejectedError("photo_count_invalid")
    images = []
    total = 0
    size = frame_size(kind)
    for key in keys:
        data = load(key)
        total += len(data)
        if total > MAX_PHOTO_BYTES:
            raise RejectedError("photos_too_large")
        if image_mode == "first_frame":
            data = fit_first_frame(data, size)
        images.append(data)
    return tuple(images)
