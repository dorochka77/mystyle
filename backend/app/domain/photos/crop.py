"""Кадр 9:16 для ролика: ставится автоматически по лицу.

Если лицо у края снимка, кадр может немного выйти за фото (до MAX_OVERFLOW
своей ширины/высоты): пустое место заполняет размытый фон (см. frame.py).
"""

from dataclasses import dataclass

from app.domain.photos.faces import Face

RATIO_W, RATIO_H = 9, 16
# Где по высоте кадра должен оказаться центр лица (доля сверху).
FACE_CENTER_Y = 0.38
# Насколько кадр может выйти за край фото, доля его размера.
MAX_OVERFLOW = 0.25
# Меньший выход за край не дорисовываем, а просто прижимаем кадр к краю.
MIN_OVERFLOW = 0.05


@dataclass(frozen=True)
class Crop:
    x: int
    y: int
    w: int
    h: int


def crop_size(width: int, height: int) -> tuple[int, int]:
    """Самый большой прямоугольник 9:16, который помещается в фото."""
    if width * RATIO_H >= height * RATIO_W:  # фото шире 9:16: кадр во всю высоту
        return min(width, round(height * RATIO_W / RATIO_H)), height
    return width, min(height, round(width * RATIO_H / RATIO_W))


def _clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(v, hi))


def default_crop(width: int, height: int, face: Face | None) -> Crop:
    w, h = crop_size(width, height)
    if face is None:
        return Crop((width - w) // 2, (height - h) // 2, w, h)
    cx = face.x + face.w // 2
    cy = face.y + face.h // 2
    ox, oy = round(w * MAX_OVERFLOW), round(h * MAX_OVERFLOW)
    x = _clamp(cx - w // 2, -ox, width - w + ox)
    # Сверху фон добавить можно (место над головой), снизу нельзя: обрезанный
    # подбородок над размытой полосой выглядит плохо.
    y = _clamp(round(cy - FACE_CENTER_Y * h), -oy, height - h)
    x = _snap(x, width - w, round(w * MIN_OVERFLOW))
    y = _snap(y, height - h, round(h * MIN_OVERFLOW))
    return Crop(x, y, w, h)


def _snap(v: int, hi: int, tol: int) -> int:
    """Если кадр вылез за край чуть-чуть, вернуть его внутрь фото."""
    if -tol <= v < 0:
        return 0
    if hi < v <= hi + tol:
        return hi
    return v
