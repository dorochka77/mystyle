"""Похож ли человек на картинке на исходное фото. Бесплатно, на процессоре сервера.

Модели OpenCV Zoo: YuNet ищет лицо (MIT), SFace даёт вектор лица (Apache 2.0).
Косинус векторов: та же женщина на картинках разбора 0.84-0.88, чужое лицо около 0.3
(замер 11.12.2026). OpenCV считает «тот же человек» от 0.363.
"""

from __future__ import annotations

import functools
import os
import threading

import cv2
import numpy as np

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
# Одна пара сетей на процесс под замком: по копии на каждый из 12 потоков рисования
# съели бы сотни мегабайт на сервере с 2 ГБ, а сам замер занимает доли секунды.
_lock = threading.Lock()
DETECT_SIDE = 640


@functools.cache
def _models() -> tuple[cv2.FaceDetectorYN, cv2.FaceRecognizerSF]:
    """Сети OpenCV не потокобезопасны: зовём их только под _lock."""
    return (
        cv2.FaceDetectorYN.create(
            os.path.join(D, "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.6
        ),
        cv2.FaceRecognizerSF.create(os.path.join(D, "face_recognition_sface_2021dec.onnx"), ""),
    )


def face_vector(jpeg: bytes) -> np.ndarray | None:
    im = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        return None
    h, w = im.shape[:2]
    # Детектор на полном кадре 2-3 тыс. px держал сотни мегабайт буферов. Ищем лицо
    # на копии до DETECT_SIDE px, а вектор считаем по исходнику: точки лица масштабируем.
    k = min(1.0, DETECT_SIDE / max(h, w))
    small = (
        im if k >= 1 else cv2.resize(im, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    )
    with _lock:
        det, rec = _models()
        det.setInputSize((small.shape[1], small.shape[0]))
        _, faces = det.detect(small)
        if faces is None or len(faces) == 0:
            return None
        face = faces[int(np.argmax(faces[:, 2] * faces[:, 3]))].copy()
        face[:14] /= k
        return np.asarray(rec.feature(rec.alignCrop(im, face))).copy()


@functools.lru_cache(maxsize=8)
def _source_vector(jpeg: bytes) -> np.ndarray | None:
    return face_vector(jpeg)


def likeness(source: bytes, drawn: bytes) -> float | None:
    """Косинус лица на картинке к лицу на исходнике. None, если лица не нашли."""
    a = _source_vector(source)
    b = face_vector(drawn)
    if a is None or b is None:
        return None
    with _lock:
        _, rec = _models()
        return float(rec.match(a, b, cv2.FaceRecognizerSF_FR_COSINE))
