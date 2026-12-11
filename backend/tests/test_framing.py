"""Кадрирование перед рисованием: маска от нейронки и откат на сегментатор."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from app.application.razbor.service import Drawn
from app.infrastructure.razbor import framing


def _jpeg(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr.astype(np.uint8)).save(buf, "JPEG", quality=95)
    return buf.getvalue()


def _scene() -> np.ndarray:
    """Пёстрый фон и тёмный «человек» в центре."""
    rng = np.random.default_rng(1)
    arr = rng.integers(0, 255, (400, 300, 3)).astype(np.float32)
    arr[120:400, 90:210] = (60, 40, 30)
    return arr


def _green(shift: int = 0) -> np.ndarray:
    arr = np.zeros((400, 300, 3), np.float32)
    arr[:] = (0, 255, 0)
    arr[120:400, 90 + shift : 210 + shift] = (60, 40, 30)
    return arr


FACE = np.array([[110, 150], [190, 150], [150, 250], [150, 200]], np.float32)


@pytest.fixture
def fake_face(monkeypatch: pytest.MonkeyPatch) -> None:
    def points(rgb: np.ndarray) -> np.ndarray | None:
        dark = (rgb.astype(np.float32).sum(axis=2) < 200)[150]
        cols = np.nonzero(dark)[0]
        if len(cols) == 0:
            return None
        dx = float(cols.mean()) - 150
        return FACE + np.array([dx, 0], np.float32)

    monkeypatch.setattr(framing, "_points", points)
    monkeypatch.setattr(framing, "_segmenter_alpha", lambda rgb: np.ones(rgb.shape[:2], np.float32))


def test_green_alpha_separates_person() -> None:
    a = framing.green_alpha(_green().astype(np.uint8))
    assert a[10, 10] == 0
    assert a[300, 150] == 1


def test_no_face_returns_original_without_calling_matte() -> None:
    called = []
    src = _jpeg(np.full((200, 200, 3), 128))
    got = framing.prepare_for_draw(src, lambda j, p: called.append(1) or Drawn(b""))
    assert got.data == src
    assert got.cost_kopecks == 0
    assert not called


def test_matte_mask_replaces_background(fake_face: None) -> None:
    green = _jpeg(_green(shift=12))  # нейронка чуть сдвинула кадр
    got = framing.prepare_for_draw(_jpeg(_scene()), lambda j, p: Drawn(green, 97))
    assert got.cost_kopecks == 97
    out = np.asarray(Image.open(io.BytesIO(got.data)).convert("RGB")).astype(int)
    corner = out[5, 5]
    assert np.abs(corner - np.array(framing.BACKGROUND_RGB)).max() < 12


def test_broken_matte_falls_back_to_segmenter(fake_face: None) -> None:
    def boom(jpeg: bytes, prompt: str) -> Drawn:
        raise RuntimeError("routerai down")

    got = framing.prepare_for_draw(_jpeg(_scene()), boom)
    assert got.cost_kopecks == 0
    assert got.data


def test_matte_without_face_is_rejected_but_paid(fake_face: None) -> None:
    empty = _jpeg(np.full((400, 300, 3), (0, 255, 0)))
    got = framing.prepare_for_draw(_jpeg(_scene()), lambda j, p: Drawn(empty, 97))
    assert got.cost_kopecks == 97
