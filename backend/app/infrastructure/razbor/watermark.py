"""Лёгкий полупрозрачный диагональный водяной знак для бесплатного мини-разбора (Pillow)."""

import io
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DEFAULT_TEXT = "myfacestyle.ru"

_FONT_CANDIDATES = (
    Path(__file__).resolve().parents[1] / "generation" / "assets" / "LiberationSans-Bold.ttf",
    Path(__file__).resolve().parents[1] / "generation" / "assets" / "LiberationSans-Regular.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def apply_preview_watermark(jpeg: bytes, text: str = DEFAULT_TEXT) -> bytes:
    """Накладывает 3 редких диагональных штриха с прозрачностью ~24%.

    Лицо и стрижка хорошо читаются, но изображение отмечено как превью.
    """
    with Image.open(io.BytesIO(jpeg)) as src:
        base_img = src.convert("RGBA")
    w, h = base_img.size
    font_size = max(22, min(48, round(min(w, h) * 0.052)))
    font = _load_font(font_size)

    diag = int(math.ceil(math.hypot(w, h))) + 40
    overlay = Image.new("RGBA", (diag, diag), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    bbox = draw.textbbox((0, 0), text, font=font)
    tw = max(1, bbox[2] - bbox[0])

    # 3 редких диагональных штриха, прозрачность ~24% (62/255).
    for idx, frac in enumerate((0.30, 0.52, 0.74)):
        y = int(diag * frac)
        shift = round(min(w, h) * 0.05)
        x = (diag - tw) // 2 + (shift if idx % 2 == 1 else -shift)
        draw.text((x + 2, y + 2), text, font=font, fill=(26, 10, 20, 40))
        draw.text((x, y), text, font=font, fill=(255, 255, 255, 62))

    rotated = overlay.rotate(24, resample=Image.Resampling.BICUBIC, expand=False)
    left = (diag - w) // 2
    top = (diag - h) // 2
    cropped = rotated.crop((left, top, left + w, top + h))

    combined = Image.alpha_composite(base_img, cropped).convert("RGB")
    out = io.BytesIO()
    combined.save(out, format="JPEG", quality=90, optimize=True)
    return out.getvalue()
