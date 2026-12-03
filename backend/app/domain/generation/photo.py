"""Фото-товар: распознавание готовой картинки по сигнатуре."""

MAX_PHOTO_BYTES = 30 * 1024 * 1024


def image_type(data: bytes) -> str | None:
    """MIME готовой картинки по сигнатуре; None — это не картинка."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def result_type(data: bytes) -> str:
    return image_type(data) or "video/mp4"


def extension(content_type: str) -> str:
    return {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(content_type, "mp4")
