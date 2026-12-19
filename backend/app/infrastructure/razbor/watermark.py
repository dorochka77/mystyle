"""Лёгкий полупрозрачный диагональный водяной знак для бесплатного мини-разбора (Pillow)."""

import functools
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DEFAULT_TEXT = "myfacestyle.ru"

_FONT_CANDIDATES = (
    Path(__file__).resolve().parents[1] / "generation" / "assets" / "LiberationSans-Bold.ttf",
    Path(__file__).resolve().parents[1] / "generation" / "assets" / "LiberationSans-Regular.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
)


@functools.lru_cache(maxsize=16)
def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


@functools.lru_cache(maxsize=32)
def _rotated_stamp(text: str, font_size: int) -> Image.Image:
    """Рендерит и поворачивает один компактный штамп текста, кэшируя его между задачами."""
    font = _load_font(font_size)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1), (0, 0, 0, 0)))
    bbox = probe.textbbox((0, 0), text, font=font)
    tw = max(1, bbox[2] - bbox[0])
    th = max(1, bbox[3] - bbox[1])
    pad = 8
    stamp = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(stamp)
    ox, oy = pad - bbox[0], pad - bbox[1]
    draw.text((ox + 2, oy + 2), text, font=font, fill=(26, 10, 20, 40))
    draw.text((ox, oy), text, font=font, fill=(255, 255, 255, 62))
    return stamp.rotate(24, resample=Image.Resampling.BICUBIC, expand=True)


def apply_preview_watermark(jpeg: bytes, text: str = DEFAULT_TEXT) -> bytes:
    """Накладывает 3 редких диагональных штриха с прозрачностью ~24%.

    Лицо и стрижка хорошо читаются, но изображение отмечено как превью.
    """
    with Image.open(io.BytesIO(jpeg)) as src:
        base_img = src.convert("RGB")
    w, h = base_img.size
    font_size = max(22, min(48, round(min(w, h) * 0.052)))
    stamp = _rotated_stamp(text, font_size)
    sw, sh = stamp.size
    shift = round(min(w, h) * 0.06)

    # 3 редких диагональных штриха, прозрачность ~24% (62/255).
    for idx, frac in enumerate((0.26, 0.50, 0.74)):
        cx = w // 2 + (shift if idx % 2 == 1 else -shift)
        cy = int(h * frac)
        base_img.paste(stamp, (cx - sw // 2, cy - sh // 2), stamp)

    out = io.BytesIO()
    base_img.save(out, format="JPEG", quality=90, optimize=True)
    return out.getvalue()
