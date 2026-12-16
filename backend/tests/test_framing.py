"""Кадрирование перед рисованием: кадр вокруг лица и студийный фон без платных вызовов."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from app.infrastructure.razbor import framing


def _jpeg(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr.astype(np.uint8)).save(buf, "JPEG", quality=95)
    return buf.getvalue()


def _scene(h: int = 400, w: int = 300) -> np.ndarray:
    """Пёстрый фон и тёмный «человек» в центре."""
    rng = np.random.default_rng(1)
    arr = rng.integers(0, 255, (h, w, 3)).astype(np.float32)
    arr[int(h * 0.3) :, int(w * 0.3) : int(w * 0.7)] = (60, 40, 30)
    return arr


FACE = np.array([[110, 150], [190, 150], [150, 250], [150, 200]], np.float32)


@pytest.fixture
def fake_face(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(framing, "_points", lambda rgb: FACE * (rgb.shape[1] / 300))

    def person_only(rgb: np.ndarray) -> np.ndarray:
        return (rgb.astype(np.float32).sum(axis=2) < 200).astype(np.float32)

    monkeypatch.setattr(framing, "_segmenter_alpha", person_only)


def test_no_face_returns_original() -> None:
    src = _jpeg(np.full((200, 200, 3), 128))
    got = framing.prepare_for_draw(src)
    assert got.data == src
    assert got.cost_kopecks == 0


def test_background_is_replaced_and_free(fake_face: None) -> None:
    got = framing.prepare_for_draw(_jpeg(_scene()))
    assert got.cost_kopecks == 0
    out = np.asarray(Image.open(io.BytesIO(got.data)).convert("RGB")).astype(int)
    assert np.abs(out[3, 3] - np.array(framing.BACKGROUND_RGB)).max() < 14


def test_frame_is_three_by_four_and_capped(fake_face: None) -> None:
    got = framing.prepare_for_draw(_jpeg(_scene(4000, 3000)))
    with Image.open(io.BytesIO(got.data)) as im:
        w, h = im.size
    assert max(w, h) <= framing.OUT_SIDE
    assert abs(w / h - 3 / 4) < 0.02
