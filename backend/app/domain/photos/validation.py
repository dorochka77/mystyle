"""Проверка и нормализация загруженного фото.

Не доверяем ни имени файла, ни Content-Type: формат определяем по первым байтам,
размер в пикселях проверяем до декодирования, на выходе всегда чистый JPEG без EXIF.
"""

import io
import warnings
from dataclasses import dataclass
from enum import StrEnum

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

# Фото с iPhone (HEIC/HEIF) открываем как обычные и сохраняем в JPEG.
register_heif_opener()

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_PIXELS = 40_000_000
MIN_SHORT_SIDE = 512
MAX_ASPECT = 3.0
OUTPUT_LONG_SIDE = 2048
OUTPUT_QUALITY = 90

# Глобальный предохранитель Pillow: всё, что больше, он откажется декодировать сам.
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class PhotoError(StrEnum):
    EMPTY = "photo_empty"
    TOO_BIG_FILE = "photo_too_big"
    UNSUPPORTED = "photo_unsupported_format"
    BROKEN = "photo_broken"
    TOO_MANY_PIXELS = "photo_too_many_pixels"
    TOO_SMALL = "photo_too_small"
    BAD_ASPECT = "photo_bad_aspect"


class PhotoRejectedError(Exception):
    def __init__(self, code: PhotoError) -> None:
        super().__init__(code.value)
        self.code = code


@dataclass(frozen=True)
class NormalizedPhoto:
    jpeg: bytes
    width: int
    height: int


# MPO — это JPEG с картой HDR внутри: так iPhone отдаёт фото в браузер. Берём основной кадр.
_FORMATS = {"JPEG", "MPO", "PNG", "WEBP", "HEIF"}


def sniff(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    if data[4:8] == b"ftyp" and _ftyp_brands(data) & _HEIF_BRANDS:
        return "HEIF"
    return None


# Метки HEIF/HEIC: iPhone пишет разные (heic, heix, MiHE, MiHB, tmap для HDR и т. п.).
_HEIF_BRANDS = {
    b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"hevm", b"hevs",
    b"mif1", b"mif2", b"msf1", b"miaf", b"MiHE", b"MiHA", b"MiHB", b"MiPr",
}  # fmt: skip


def _ftyp_brands(data: bytes) -> set[bytes]:
    """Основная и совместимые метки из первого блока ftyp."""
    size = int.from_bytes(data[:4], "big")
    end = min(max(size, 16), len(data), 256)
    return {data[8:12]} | {data[i : i + 4] for i in range(16, end - 3, 4)}


def describe_head(data: bytes) -> str:
    """Первые байты файла для журнала: по ним видно, что за формат прислали."""
    return data[:32].hex()


def normalize(data: bytes) -> NormalizedPhoto:
    if not data:
        raise PhotoRejectedError(PhotoError.EMPTY)
    if len(data) > MAX_UPLOAD_BYTES:
        raise PhotoRejectedError(PhotoError.TOO_BIG_FILE)
    kind = sniff(data)
    if kind is None:
        raise PhotoRejectedError(PhotoError.UNSUPPORTED)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            src = Image.open(io.BytesIO(data), formats=[kind])
            if src.format not in _FORMATS:
                raise PhotoRejectedError(PhotoError.UNSUPPORTED)
            w, h = src.size
            if w * h > MAX_PIXELS:
                raise PhotoRejectedError(PhotoError.TOO_MANY_PIXELS)
            src.seek(0)
            src.load()
    except PhotoRejectedError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise PhotoRejectedError(PhotoError.TOO_MANY_PIXELS) from e
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as e:
        raise PhotoRejectedError(PhotoError.BROKEN) from e

    im: Image.Image = ImageOps.exif_transpose(src)
    w, h = im.size
    if min(w, h) < MIN_SHORT_SIDE:
        raise PhotoRejectedError(PhotoError.TOO_SMALL)
    if max(w, h) / min(w, h) > MAX_ASPECT:
        raise PhotoRejectedError(PhotoError.BAD_ASPECT)

    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.getchannel("A"))
        im = bg
    else:
        im = im.convert("RGB")
    if max(im.size) > OUTPUT_LONG_SIDE:
        im.thumbnail((OUTPUT_LONG_SIDE, OUTPUT_LONG_SIDE), Image.Resampling.LANCZOS)

    out = io.BytesIO()
    im.save(
        out, "JPEG", quality=OUTPUT_QUALITY, optimize=True
    )  # без exif: геометка и прочее удалены
    return NormalizedPhoto(jpeg=out.getvalue(), width=im.width, height=im.height)
