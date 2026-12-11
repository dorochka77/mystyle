"""Похожесть лица: без лица честно говорим «не знаю», а не ноль."""

import io

from PIL import Image

from app.infrastructure.razbor.likeness import face_vector, likeness


def _blank() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 400), (200, 190, 180)).save(buf, "JPEG")
    return buf.getvalue()


def test_no_face_gives_none() -> None:
    assert face_vector(_blank()) is None
    assert likeness(_blank(), _blank()) is None


def test_garbage_bytes_give_none() -> None:
    assert face_vector(b"not a jpeg") is None
