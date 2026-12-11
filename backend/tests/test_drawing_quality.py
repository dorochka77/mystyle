"""Картинки модели храним в полном размере, без пережатия."""

import io

from PIL import Image

from app.infrastructure.razbor.drawing import _as_jpeg


def _img(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (1536, 2048), (200, 150, 100)).save(buf, fmt)
    return buf.getvalue()


def test_jpeg_from_model_is_kept_byte_for_byte():
    raw = _img("JPEG")
    assert _as_jpeg(raw) == raw


def test_png_becomes_full_size_jpeg():
    out = Image.open(io.BytesIO(_as_jpeg(_img("PNG"))))
    assert out.format == "JPEG"
    assert out.size == (1536, 2048)
