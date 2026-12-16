"""Подготовка фото для нейронки картинок: голова с плечами на ровном фоне.

Раньше в модель уходило всё фото с фоном, и на пёстром фоне она путалась: лицо
выходило «приклеенным», стрижки одинаковыми (разбор 11.12, 10:58). Теперь кадрируем
по лицу и заменяем фон на студийный.

Всё считается локально и только на вырезанном кадре: сначала кадр 3:4 вокруг лица,
потом маска человека от сегментатора mediapipe и замена фона. Платную маску от
нейронки (flux klein) убрали 17.12: на проде её отклоняла проверка совпадения во всех
разборах, а ожидание стоило 7-50 секунд на шаге рисования.
"""

from __future__ import annotations

import io

import cv2
import mediapipe as mp
import numpy as np
from PIL import Image

from app.application.razbor.service import Drawn
from app.infrastructure.razbor.engine.measure import lm, sg

BACKGROUND_RGB = (214, 206, 196)  # тёплый серо-бежевый, как в студийных картинках разбора
# Кадр 3:4 вокруг лица: ширина в долях ширины лица, верх и низ в долях высоты лица.
WIDTH_K = 2.6
ABOVE_K = 0.95
OUT_SIDE = 1600
# Сегментатор сам работает на 256 px: крупнее кадр ему не нужен, а память растёт квадратично.
SEG_SIDE = 640


def _decode(jpeg: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(jpeg)) as im:
        return np.asarray(im.convert("RGB"))


def frame_box(points: np.ndarray, w: int, h: int) -> tuple[int, int, int, int]:
    """Прямоугольник 3:4 вокруг лица (x0, y0, x1, y1), сдвинутый внутрь кадра."""
    x_min, y_min = points.min(axis=0)
    x_max, y_max = points.max(axis=0)
    fw, fh = x_max - x_min, y_max - y_min
    cx = (x_min + x_max) / 2
    bw = fw * WIDTH_K
    bh = bw * 4 / 3
    top = y_min - fh * ABOVE_K
    # Не больше исходного кадра: уменьшаем с сохранением 3:4.
    scale = min(1.0, w / bw, h / bh)
    bw, bh = bw * scale, bh * scale
    x0 = min(max(0.0, cx - bw / 2), w - bw)
    y0 = min(max(0.0, top), h - bh)
    return round(x0), round(y0), round(x0 + bw), round(y0 + bh)


def _points(rgb: np.ndarray) -> np.ndarray | None:
    h, w = rgb.shape[:2]
    found = lm().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    if not found.face_landmarks:
        return None
    return np.array([[p.x * w, p.y * h] for p in found.face_landmarks[0]], dtype=np.float32)


def _segmenter_alpha(rgb: np.ndarray) -> np.ndarray:
    """Маска человека 0..1 размером с кадр. Сегментатору отдаём уменьшенную копию."""
    h, w = rgb.shape[:2]
    k = min(1.0, SEG_SIDE / max(h, w))
    small = (
        rgb
        if k >= 1
        else cv2.resize(rgb, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    )
    mask = (
        sg()
        .segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(small)))
        .category_mask.numpy_view()[:, :, 0]
    )
    person = (mask != 0).astype(np.float32)
    if person.shape != (h, w):
        person = cv2.resize(person, (w, h), interpolation=cv2.INTER_LINEAR)
    blur = max(3, int(min(w, h) * 0.006) | 1)
    return np.asarray(cv2.GaussianBlur(person, (blur, blur), 0), dtype=np.float32)


def prepare_for_draw(jpeg: bytes) -> Drawn:
    """Кадр голова-плечи на ровном фоне. Без лица отдаём исходник."""
    rgb = _decode(jpeg)
    h, w = rgb.shape[:2]
    points = _points(rgb)
    if points is None:
        return Drawn(data=jpeg)
    x0, y0, x1, y1 = frame_box(points, w, h)
    crop = rgb[y0:y1, x0:x1]
    del rgb
    k = OUT_SIDE / max(crop.shape[:2])
    if k < 1:
        size = (round(crop.shape[1] * k), round(crop.shape[0] * k))
        crop = cv2.resize(crop, size, interpolation=cv2.INTER_AREA)
    alpha = _segmenter_alpha(crop)[:, :, None]
    out = crop.astype(np.float32)
    out *= alpha
    out += np.asarray(BACKGROUND_RGB, np.float32) * (1 - alpha)
    buf = io.BytesIO()
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(buf, "JPEG", quality=92)
    return Drawn(data=buf.getvalue())
