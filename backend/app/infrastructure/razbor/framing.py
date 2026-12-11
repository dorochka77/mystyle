"""Подготовка фото для нейронки картинок: голова с плечами на ровном фоне.

Раньше в модель уходило всё фото с фоном, и на пёстром фоне она путалась: лицо
выходило «приклеенным», стрижки одинаковыми (разбор 11.12, 10:58). Теперь кадрируем
по лицу и заменяем фон на студийный.

Контур человека берём у нейронки картинок (flux klein, ~1 ₽): просим её поставить
зелёный фон, по зелёному строим маску, переносим её на исходник по точкам лица.
Пиксели лица и волос остаются исходными, нейронка их не перерисовывает. Если она
упала или ответила не тем, маску делает сегментатор mediapipe (края грубее).
"""

from __future__ import annotations

import io
import logging
from collections.abc import Callable

import cv2
import mediapipe as mp
import numpy as np
from PIL import Image

from app.application.razbor.service import Drawn
from app.infrastructure.razbor.engine.measure import lm, sg

log = logging.getLogger(__name__)

Matte = Callable[[bytes, str], Drawn]
MATTE_PROMPT = (
    "Replace the entire background with a flat solid pure green (#00FF00) chroma key backdrop, "
    "evenly lit, no shadows. Do not change the person at all: identical face, hair strands, "
    "clothes, pose, position and framing. Keep every hair strand."
)
# Мягкий порог по расстоянию от цвета фона: до LO фон, после LO+SPAN человек.
GREEN_LO = 30.0
GREEN_SPAN = 50.0
# Маска нейронки годна, если перенос по лицу почти без масштаба и человек занимает разумную долю.
MAX_SCALE_DRIFT = 0.15
PERSON_SHARE = (0.08, 0.95)

BACKGROUND_RGB = (214, 206, 196)  # тёплый серо-бежевый, как в студийных картинках разбора
# Кадр 3:4 вокруг лица: ширина в долях ширины лица, верх и низ в долях высоты лица.
WIDTH_K = 2.6
ABOVE_K = 0.95
OUT_SIDE = 1600


def _decode(jpeg: bytes) -> np.ndarray:
    im = Image.open(io.BytesIO(jpeg)).convert("RGB")
    return np.asarray(im)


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
    h, w = rgb.shape[:2]
    mask = (
        sg()
        .segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
        .category_mask.numpy_view()[:, :, 0]
    )
    if mask.shape != (h, w):
        mask = cv2.resize(mask.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
    person = (mask != 0).astype(np.float32)
    blur = max(3, int(min(w, h) * 0.006) | 1)
    return np.asarray(cv2.GaussianBlur(person, (blur, blur), 0), dtype=np.float32)


def green_alpha(green: np.ndarray) -> np.ndarray:
    """Альфа человека на картинке с зелёным фоном: 0 фон, 1 человек."""
    h = green.shape[0]
    ref = np.median(green[: max(4, h // 25)].reshape(-1, 3), axis=0)
    dist = np.linalg.norm(green.astype(np.float32) - ref, axis=2)
    return np.asarray(np.clip((dist - GREEN_LO) / GREEN_SPAN, 0, 1), dtype=np.float32)


def _matte_alpha(rgb: np.ndarray, points: np.ndarray, green_jpeg: bytes) -> np.ndarray | None:
    """Маска с зелёной картинки, перенесённая на исходник. None, если не совпало."""
    green = _decode(green_jpeg)
    gp = _points(green)
    if gp is None:
        return None
    m, _ = cv2.estimateAffinePartial2D(gp, points)
    if m is None or abs(float(np.hypot(m[0, 0], m[0, 1])) - 1) > MAX_SCALE_DRIFT:
        return None
    h, w = rgb.shape[:2]
    alpha = cv2.warpAffine(green_alpha(green), m, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
    share = float(alpha.mean())
    if not PERSON_SHARE[0] <= share <= PERSON_SHARE[1]:
        return None
    return np.asarray(alpha, dtype=np.float32)


def prepare_for_draw(jpeg: bytes, matte: Matte | None = None) -> Drawn:
    """Кадр голова-плечи на ровном фоне. Без лица отдаём исходник."""
    rgb = _decode(jpeg)
    h, w = rgb.shape[:2]
    points = _points(rgb)
    if points is None:
        return Drawn(data=jpeg)
    alpha: np.ndarray | None = None
    cost = 0
    if matte is not None:
        try:
            got = matte(jpeg, MATTE_PROMPT)
            cost = got.cost_kopecks
            alpha = _matte_alpha(rgb, points, got.data)
            if alpha is None:
                log.warning("razbor matte rejected, falling back to segmenter")
        except Exception:
            log.warning("razbor matte failed, falling back to segmenter", exc_info=True)
    if alpha is None:
        alpha = _segmenter_alpha(rgb)
    bg = np.empty_like(rgb, dtype=np.float32)
    bg[:] = BACKGROUND_RGB
    a = alpha[:, :, None]
    out = rgb.astype(np.float32) * a + bg * (1 - a)
    x0, y0, x1, y1 = frame_box(points, w, h)
    crop = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)[y0:y1, x0:x1])
    k = OUT_SIDE / max(crop.size)
    if k < 1:
        crop = crop.resize(
            (round(crop.width * k), round(crop.height * k)), Image.Resampling.LANCZOS
        )
    buf = io.BytesIO()
    crop.save(buf, "JPEG", quality=92)
    return Drawn(data=buf.getvalue(), cost_kopecks=cost)


# Квадрат «лицо для примерки цветов»: ширина в ширинах лица, подбородок на этой доле высоты.
# Фронт и PDF кладут цветную накидку от DRAPE_CHIN вниз, поэтому доля общая для всех.
DRAPE_SIDE_K = 2.1
DRAPE_CHIN = 0.64
DRAPE_OUT = 640


def make_drape(jpeg: bytes) -> bytes | None:
    """Квадрат с лицом из кадра голова-плечи: подбородок всегда на DRAPE_CHIN высоты.

    Пустые края (лицо у края кадра) заливаем студийным фоном. Без лица None:
    тогда сайт и PDF показывают обычные кружки палитры.
    """
    rgb = _decode(jpeg)
    points = _points(rgb)
    if points is None:
        return None
    x_min, _ = points.min(axis=0)
    x_max, chin = points.max(axis=0)
    side = (x_max - x_min) * DRAPE_SIDE_K
    x0 = round((x_min + x_max) / 2 - side / 2)
    y0 = round(chin - side * DRAPE_CHIN)
    s = round(side)
    canvas = Image.new("RGB", (s, s), BACKGROUND_RGB)
    canvas.paste(Image.fromarray(rgb), (-x0, -y0))
    canvas = canvas.resize((DRAPE_OUT, DRAPE_OUT), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    canvas.save(buf, "JPEG", quality=88)
    return buf.getvalue()
