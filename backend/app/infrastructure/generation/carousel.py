"""Карусель из пяти JPEG 1080×1920 для публикации фототовара в соцсетях.

Без нейросети: пример товара, короткие надписи и макет телефона с шагами на сайте.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.domain.generation.execution import InvalidVideoError

SOCIAL_W, SOCIAL_H = 1080, 1920
CAROUSEL_SLIDE_COUNT = 5
# Смена макета или шрифта сбрасывает кэш файлов в хранилище.
CAROUSEL_VERSION = "carousel-v1"

_ASSETS = Path(__file__).resolve().parent / "assets"
_FONT_REGULAR = _ASSETS / "LiberationSans-Regular.ttf"
_FONT_BOLD = _ASSETS / "LiberationSans-Bold.ttf"

# Цвета витрины myfacevideo.ru.
_PAPER = (13, 12, 11)
_INK = (245, 239, 230)
_ACCENT = (255, 106, 61)
_MUTED = (160, 150, 138)
_STONE = (61, 55, 50)
_LINE = (46, 42, 38)
_CARD = (24, 22, 20)
_RAISED = (34, 31, 28)
_ON_ACCENT = (20, 12, 8)
_WHITE = (255, 255, 255)

# Текст не заходит в кнопки ТикТока: сверху ~200 px, снизу ~480 px.
_SAFE_TOP = 220
_SAFE_BOTTOM = 1440


def render_carousel(example: bytes, *, title: str, price_kopecks: int) -> list[bytes]:
    """Пять кадров карусели. Первый и последний — пример, средние — шаги с телефона."""
    photo = _cover(_open_rgb(example), SOCIAL_W, SOCIAL_H)
    price = f"{price_kopecks // 100} руб."
    return [
        _hero(photo, "Хочешь так же\nсо своим лицом?", "Листай"),
        _step_open(photo, title, price),
        _step_choose(photo, title, price),
        _step_upload(title),
        _hero(photo, "Готово: фото\nсо своим лицом", "Ссылка в шапке профиля"),
    ]


def _open_rgb(data: bytes) -> Image.Image:
    try:
        loaded = Image.open(io.BytesIO(data))
        loaded.load()
    except (OSError, ValueError) as error:
        raise InvalidVideoError("probe_failed") from error
    return loaded.convert("RGB")


def _cover(photo: Image.Image, width: int, height: int, focus: float = 0.25) -> Image.Image:
    scale = max(width / photo.width, height / photo.height)
    size = (max(1, round(photo.width * scale)), max(1, round(photo.height * scale)))
    fitted = photo.resize(size, Image.Resampling.LANCZOS)
    left = (fitted.width - width) // 2
    if fitted.height > height:
        top = max(0, min(round((fitted.height - height) * focus), fitted.height - height))
    else:
        top = (fitted.height - height) // 2
    return fitted.crop((left, top, left + width, top + height))


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    path = _FONT_BOLD if bold else _FONT_REGULAR
    try:
        return ImageFont.truetype(path, size=size)
    except OSError as error:
        raise InvalidVideoError("social_render_failed") from error


def _jpeg(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.convert("RGB").save(buf, "JPEG", quality=92, optimize=True)
    return buf.getvalue()


def _lines(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    out: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not words:
            out.append("")
            continue
        current = words[0]
        for word in words[1:]:
            trial = f"{current} {word}"
            if font.getbbox(trial)[2] - font.getbbox(trial)[0] <= max_width:
                current = trial
            else:
                out.append(current)
                current = word
        out.append(current)
    return out


def _draw_center(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    cx: int,
    top: int,
    fill: tuple[int, int, int],
    *,
    gap: int = 10,
) -> int:
    y = top
    for line in lines:
        box = font.getbbox(line)
        width, height = box[2] - box[0], box[3] - box[1]
        draw.text((cx - width // 2, y - box[1]), line, font=font, fill=fill)
        y += int(height) + gap
    return y


def _bottom_shade(base: Image.Image, top: int) -> Image.Image:
    shade = Image.new("L", (base.width, base.height), 0)
    draw = ImageDraw.Draw(shade)
    span = base.height - top
    for y in range(top, base.height):
        alpha = min(210, int(230 * (y - top) / max(1, span)))
        draw.line([(0, y), (base.width, y)], fill=alpha)
    overlay = Image.new("RGB", base.size, (0, 0, 0))
    return Image.composite(overlay, base, shade)


def _hero(photo: Image.Image, title: str, caption: str) -> bytes:
    frame = _bottom_shade(photo.copy(), 980)
    draw = ImageDraw.Draw(frame)
    title_font = _font(True, 72)
    caption_font = _font(True, 56)
    title_lines = _lines(title, title_font, 900)
    title_bottom = _draw_center(draw, title_lines, title_font, SOCIAL_W // 2, 1080, _WHITE, gap=12)
    _draw_center(
        draw,
        _lines(caption, caption_font, 900),
        caption_font,
        SOCIAL_W // 2,
        title_bottom + 28,
        _ACCENT,
        gap=8,
    )
    return _jpeg(frame)


def _step_canvas(caption: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    frame = Image.new("RGB", (SOCIAL_W, SOCIAL_H), _PAPER)
    draw = ImageDraw.Draw(frame)
    heading = _font(True, 56)
    _draw_center(
        draw,
        _lines(caption, heading, 920),
        heading,
        SOCIAL_W // 2,
        _SAFE_TOP,
        _INK,
        gap=10,
    )
    return frame, draw


def _phone_box() -> tuple[int, int, int, int]:
    # Телефон в безопасной зоне, с полями по бокам.
    left, top, right, bottom = 165, 420, 915, _SAFE_BOTTOM
    return left, top, right, bottom


def _draw_phone(frame: Image.Image, draw: ImageDraw.ImageDraw) -> tuple[int, int, int, int]:
    left, top, right, bottom = _phone_box()
    draw.rounded_rectangle(
        (left - 14, top - 14, right + 14, bottom + 14),
        radius=56,
        fill=(28, 26, 24),
    )
    draw.rounded_rectangle((left, top, right, bottom), radius=44, fill=_PAPER)
    # Камера и индикатор.
    mid = (left + right) // 2
    draw.rounded_rectangle((mid - 46, top + 14, mid + 46, top + 28), radius=8, fill=_STONE)
    draw.rounded_rectangle((mid - 40, bottom - 22, mid + 40, bottom - 12), radius=5, fill=_STONE)
    screen = (left + 18, top + 44, right - 18, bottom - 32)
    draw.rounded_rectangle(screen, radius=28, fill=_PAPER)
    return screen


def _chrome(
    draw: ImageDraw.ImageDraw,
    screen: tuple[int, int, int, int],
    url: str = "myfacevideo.ru",
) -> int:
    sl, st, sr, _sb = screen
    y = st + 16
    logo = _font(True, 28)
    draw.text((sl + 24, y), "myfacevideo", font=logo, fill=_INK)
    y += 48
    draw.rounded_rectangle((sl + 20, y, sr - 20, y + 44), radius=14, fill=_RAISED)
    bar = _font(False, 22)
    draw.text((sl + 36, y + 10), url, font=bar, fill=_MUTED)
    return y + 60


def _product_card(
    frame: Image.Image,
    draw: ImageDraw.ImageDraw,
    photo: Image.Image,
    box: tuple[int, int, int, int],
    title: str,
    price: str,
    *,
    highlight: bool = False,
) -> None:
    left, top, right, bottom = box
    fill = _HIGHLIGHT if highlight else _CARD
    outline = _ACCENT if highlight else _LINE
    draw.rounded_rectangle(
        (left, top, right, bottom),
        radius=24,
        fill=fill,
        outline=outline,
        width=3,
    )
    pad = 12
    thumb_h = int((right - left - 2 * pad) * 16 / 9)
    thumb_box = (left + pad, top + pad, right - pad, top + pad + thumb_h)
    if thumb_box[3] > bottom - 88:
        thumb_box = (left + pad, top + pad, right - pad, bottom - 88)
    thumb = _cover(photo, thumb_box[2] - thumb_box[0], thumb_box[3] - thumb_box[1])
    mask = Image.new("L", thumb.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, thumb.width, thumb.height), radius=16, fill=255)
    frame.paste(thumb, (thumb_box[0], thumb_box[1]), mask)
    title_font = _font(True, 26)
    price_font = _font(True, 24)
    text_y = thumb_box[3] + 12
    name = _lines(title, title_font, right - left - 32)[:2]
    x = left + 18
    for line in name:
        draw.text((x, text_y), line, font=title_font, fill=_INK)
        text_y += 32
    draw.text((x, text_y + 2), price, font=price_font, fill=_ACCENT)


_HIGHLIGHT = (74, 42, 28)


def _step_open(photo: Image.Image, title: str, price: str) -> bytes:
    frame, draw = _step_canvas("Открой сайт")
    screen = _draw_phone(frame, draw)
    sl, _st, sr, sb = screen
    content_top = _chrome(draw, screen)
    lead = _font(True, 30)
    lead_lines = _lines("Сделай фото со своим лицом", lead, sr - sl - 48)
    y = content_top + 8
    for line in lead_lines:
        draw.text((sl + 24, y), line, font=lead, fill=_INK)
        y += 38
    card_w = sr - sl - 48
    card_h = min(int(card_w * 1.25), sb - y - 28)
    card_box = (sl + 24, y + 12, sl + 24 + card_w, y + 12 + card_h)
    _product_card(frame, draw, photo, card_box, title, price)
    return _jpeg(frame)


def _step_choose(photo: Image.Image, title: str, price: str) -> bytes:
    frame, draw = _step_canvas("Выбери этот тренд")
    screen = _draw_phone(frame, draw)
    sl, _st, sr, sb = screen
    content_top = _chrome(draw, screen)
    # Крупный постер товара и кнопка «Выбрать».
    pad = 24
    poster_w = sr - sl - 2 * pad
    poster_h = min(int(poster_w * 16 / 9) - 80, sb - content_top - 200)
    poster_box = (
        sl + pad,
        content_top + 8,
        sl + pad + poster_w,
        content_top + 8 + max(280, poster_h),
    )
    if poster_box[3] > sb - 180:
        poster_box = (sl + pad, content_top + 8, sl + pad + poster_w, sb - 180)
    poster = _cover(photo, poster_box[2] - poster_box[0], poster_box[3] - poster_box[1])
    mask = Image.new("L", poster.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, poster.width, poster.height), radius=20, fill=255)
    frame.paste(poster, (poster_box[0], poster_box[1]), mask)
    y = poster_box[3] + 16
    title_font = _font(True, 32)
    for line in _lines(title, title_font, poster_w)[:2]:
        draw.text((sl + pad, y), line, font=title_font, fill=_INK)
        y += 38
    draw.text((sl + pad, y), price, font=_font(True, 28), fill=_ACCENT)
    btn_top = min(y + 52, sb - 78)
    draw.rounded_rectangle((sl + pad, btn_top, sr - pad, btn_top + 56), radius=18, fill=_ACCENT)
    label = "Выбрать"
    btn_font = _font(True, 28)
    box = btn_font.getbbox(label)
    tw, th = box[2] - box[0], box[3] - box[1]
    mid_x = (sl + pad + sr - pad) // 2
    draw.text(
        (mid_x - tw // 2, btn_top + (56 - th) // 2 - box[1]),
        label,
        font=btn_font,
        fill=_ON_ACCENT,
    )
    return _jpeg(frame)


def _step_upload(title: str) -> bytes:
    frame, draw = _step_canvas("Загрузи своё фото")
    screen = _draw_phone(frame, draw)
    sl, _st, sr, sb = screen
    content_top = _chrome(draw, screen)
    pad = 24
    y = content_top + 8
    heading = _font(True, 30)
    for line in _lines(title, heading, sr - sl - 2 * pad)[:2]:
        draw.text((sl + pad, y), line, font=heading, fill=_INK)
        y += 36
    y += 20
    draw.text((sl + pad, y), "Ваше фото", font=_font(True, 24), fill=_MUTED)
    y += 42
    zone_h = min(320, sb - y - 100)
    draw.rounded_rectangle(
        (sl + pad, y, sr - pad, y + zone_h),
        radius=22,
        fill=_RAISED,
        outline=_LINE,
        width=2,
    )
    hint = "Нажми и выбери фото"
    hint_font = _font(False, 26)
    box = hint_font.getbbox(hint)
    tw, th = box[2] - box[0], box[3] - box[1]
    mid_x = (sl + pad + sr - pad) // 2
    draw.text(
        (mid_x - tw // 2, y + zone_h // 2 - th // 2 - box[1]),
        hint,
        font=hint_font,
        fill=_MUTED,
    )
    btn_top = y + zone_h + 24
    draw.rounded_rectangle((sl + pad, btn_top, sr - pad, btn_top + 56), radius=18, fill=_ACCENT)
    label = "Продолжить"
    btn_font = _font(True, 28)
    box = btn_font.getbbox(label)
    tw, th = box[2] - box[0], box[3] - box[1]
    draw.text(
        (mid_x - tw // 2, btn_top + (56 - th) // 2 - box[1]),
        label,
        font=btn_font,
        fill=_ON_ACCENT,
    )
    return _jpeg(frame)


class CarouselRenderer:
    """Адаптер для HTTP-зависимости: версия кэша, число кадров и сборка JPEG."""

    version = CAROUSEL_VERSION
    slide_count = CAROUSEL_SLIDE_COUNT

    def render(self, example: bytes, /, *, title: str, price_kopecks: int) -> list[bytes]:
        return render_carousel(example, title=title, price_kopecks=price_kopecks)
