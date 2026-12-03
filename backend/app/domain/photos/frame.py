"""Кадр нужного соотношения из фото: само фото целиком, пустые края — размытый фон."""

import io

from PIL import Image, ImageChops, ImageEnhance, ImageFilter

from app.domain.photos.crop import Crop

FRAME_W, FRAME_H = 720, 1280
PHOTO_W, PHOTO_H = 720, 960  # 3:4, как у фото-товара
BLUR_RADIUS = 40
BG_BRIGHTNESS = 0.8
# Ширина мягкого перехода между фото и фоном, px кадра.
FEATHER = 28


def _cover(im: Image.Image, w: int, h: int) -> Image.Image:
    """Растянуть с сохранением пропорций так, чтобы закрыть w×h, и обрезать по центру."""
    k = max(w / im.width, h / im.height)
    rw, rh = max(w, round(im.width * k)), max(h, round(im.height * k))
    big = im.resize((rw, rh), Image.Resampling.BILINEAR)
    left, top = (rw - w) // 2, (rh - h) // 2
    return big.crop((left, top, left + w, top + h))


def _feather_mask(size: tuple[int, int], sides: tuple[bool, bool, bool, bool]) -> Image.Image:
    """Маска фото: мягкий переход только на тех краях, за которыми размытый фон.

    sides: (слева, сверху, справа, снизу).
    """
    w, h = size
    mask = Image.new("L", size, 255)
    ramp = Image.linear_gradient("L")  # 256×256, сверху 0, снизу 255
    left, top, right, bottom = sides
    edges = [
        (left, ramp.rotate(90, expand=True), (FEATHER, h), (0, 0)),
        (right, ramp.rotate(-90, expand=True), (FEATHER, h), (w - FEATHER, 0)),
        (top, ramp, (w, FEATHER), (0, 0)),
        (bottom, ramp.transpose(Image.Transpose.FLIP_TOP_BOTTOM), (w, FEATHER), (0, h - FEATHER)),
    ]
    for on, grad, box, at in edges:
        if not on:
            continue
        layer = Image.new("L", size, 255)
        layer.paste(grad.resize(box), at)
        mask = ImageChops.darker(mask, layer)
    return mask


def frame_size(kind: str) -> tuple[int, int]:
    """Размер холста: 9:16 для ролика, 3:4 для фото-товара."""
    return (PHOTO_W, PHOTO_H) if kind == "photo" else (FRAME_W, FRAME_H)


def fit_first_frame(jpeg: bytes, size: tuple[int, int] = (FRAME_W, FRAME_H)) -> bytes:
    """Вписать фото целиком в кадр без обрезки.

    Пустые края заливаются размытой и немного затемнённой копией этого же снимка.
    Фото увеличивается до максимального размера, который позволяет кадр: одна из сторон
    совпадает с шириной или высотой холста.
    """
    w, h = size
    with Image.open(io.BytesIO(jpeg)) as src:
        im: Image.Image = src.convert("RGB")
    small = _cover(im, max(1, w // 4), max(1, h // 4))
    bg = small.filter(ImageFilter.GaussianBlur(BLUR_RADIUS // 4)).resize(
        (w, h), Image.Resampling.BILINEAR
    )
    out = ImageEnhance.Brightness(bg).enhance(BG_BRIGHTNESS)
    scale = min(w / im.width, h / im.height)
    fw, fh = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    if fw > w or fh > h:
        scale = min(w / im.width, h / im.height)
        fw, fh = max(1, min(w, round(im.width * scale))), max(1, min(h, round(im.height * scale)))
    fg = im.resize((fw, fh), Image.Resampling.LANCZOS)
    x, y = (w - fw) // 2, (h - fh) // 2
    sides = (x > 0, y > 0, x + fw < w, y + fh < h)
    out.paste(fg, (x, y), _feather_mask(fg.size, sides) if any(sides) else None)
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=90, optimize=True)
    return buf.getvalue()


def render_frame(jpeg: bytes, crop: Crop) -> bytes:
    with Image.open(io.BytesIO(jpeg)) as src:
        im: Image.Image = src.convert("RGB")
    k = FRAME_W / crop.w
    inside = (
        crop.x >= 0 and crop.y >= 0 and crop.x + crop.w <= im.width and crop.y + crop.h <= im.height
    )
    if inside:
        out = im.crop((crop.x, crop.y, crop.x + crop.w, crop.y + crop.h)).resize(
            (FRAME_W, FRAME_H), Image.Resampling.LANCZOS
        )
    else:
        small = _cover(im, FRAME_W // 4, FRAME_H // 4)
        bg = small.filter(ImageFilter.GaussianBlur(BLUR_RADIUS // 4)).resize(
            (FRAME_W, FRAME_H), Image.Resampling.BILINEAR
        )
        out = ImageEnhance.Brightness(bg).enhance(BG_BRIGHTNESS)
        fg = im.resize((round(im.width * k), round(im.height * k)), Image.Resampling.LANCZOS)
        out.paste(
            fg,
            (round(-crop.x * k), round(-crop.y * k)),
            _feather_mask(
                fg.size,
                (crop.x < 0, crop.y < 0, crop.x + crop.w > im.width, crop.y + crop.h > im.height),
            ),
        )
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=90, optimize=True)
    return buf.getvalue()
