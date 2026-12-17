"""Полупрозрачный диагональный водяной знак для бесплатного мини-разбора (Pillow)."""

import io
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DEFAULT_TEXT = "myfacestyle.ru · превью"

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
    """Накладывает повторяющийся диагональный водяной знак поверх изображения.

    Знак покрывает всё поле, чтобы его нельзя было просто обрезать по краю,
    но остаётся полупрозрачным, чтобы лицо и стрижка хорошо читались.
    """
    with Image.open(io.BytesIO(jpeg)) as src:
        base_img = src.convert("RGBA")
    w, h = base_img.size
    font_size = max(18, min(34, round(min(w, h) * 0.036)))
    font = _load_font(font_size)

    # Холст с запасом по диагонали, чтобы после поворота покрыть все углы кадра.
    diag = int(math.ceil(math.hypot(w, h))) + 64
    overlay = Image.new("RGBA", (diag, diag), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    bbox = draw.textbbox((0, 0), text, font=font)
    tw = max(1, bbox[2] - bbox[0])
    th = max(1, bbox[3] - bbox[1])
    step_x = int(tw * 1.45)
    step_y = max(int(th * 4.4), 110)

    row = 0
    for y in range(0, diag, step_y):
        offset_x = (step_x // 2) if (row % 2 == 1) else 0
        for x in range(-step_x, diag + step_x, step_x):
            px = x + offset_x
            # Тонкая тёмная тень + светлый текст: читается и на светлых, и на тёмных волосах.
            draw.text((px + 1, y + 1), text, font=font, fill=(15, 15, 20, 72))
            draw.text((px, y), text, font=font, fill=(255, 255, 255, 122))
        row += 1

    rotated = overlay.rotate(26, resample=Image.Resampling.BICUBIC, expand=False)
    left = (diag - w) // 2
    top = (diag - h) // 2
    cropped = rotated.crop((left, top, left + w, top + h))

    combined = Image.alpha_composite(base_img, cropped).convert("RGB")
    out = io.BytesIO()
    combined.save(out, format="JPEG", quality=88, optimize=True)
    return out.getvalue()
