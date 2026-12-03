import io

from PIL import Image

from app.domain.photos.crop import Crop
from app.domain.photos.frame import (
    FRAME_H,
    FRAME_W,
    PHOTO_H,
    PHOTO_W,
    fit_first_frame,
    render_frame,
)


def jpeg(w: int, h: int, color: tuple[int, int, int] = (200, 30, 30)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "JPEG")
    return buf.getvalue()


def open_jpeg(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


def test_frame_inside_photo_is_plain_crop() -> None:
    out = open_jpeg(render_frame(jpeg(1200, 900), Crop(100, 0, 506, 900)))
    assert out.size == (FRAME_W, FRAME_H)
    r, g, _ = out.getpixel((360, 640))  # type: ignore[misc]
    assert r > 180
    assert g < 60


def test_frame_overflow_is_filled_not_black() -> None:
    # Кадр вылез влево на 100 px: слева должен быть размытый фон, а не чёрная полоса.
    out = open_jpeg(render_frame(jpeg(1200, 900), Crop(-100, 0, 506, 900)))
    assert out.size == (FRAME_W, FRAME_H)
    r, g, b = out.getpixel((10, 640))  # type: ignore[misc]
    assert r > 120  # фон из того же красного фото, затемнённый
    assert r + g + b > 150


def test_feather_only_on_filled_side() -> None:
    from app.domain.photos.frame import _feather_mask

    m = _feather_mask((400, 600), (True, False, False, False))
    assert m.getpixel((0, 300)) < 30  # левый край мягкий
    assert m.getpixel((399, 300)) == 255  # правый край резкий: там само фото
    assert m.getpixel((200, 0)) == 255


def _paint_corners(im: Image.Image, color: tuple[int, int, int], size: int = 48) -> None:
    w, h = im.size
    boxes = (
        (0, 0, size, size),
        (w - size, 0, w, size),
        (0, h - size, size, h),
        (w - size, h - size, w, h),
    )
    for box in boxes:
        im.paste(color, box)


def test_fit_landscape_fills_with_blur_not_black_and_keeps_whole_photo() -> None:
    src = Image.new("RGB", (1600, 900), (200, 30, 30))
    _paint_corners(src, (0, 0, 220), size=200)
    buf = io.BytesIO()
    src.save(buf, "JPEG", quality=95)
    out = open_jpeg(fit_first_frame(buf.getvalue()))
    assert out.size == (FRAME_W, FRAME_H)
    # Поля сверху и снизу — затемнённый красный, не чёрный.
    r, g, b = out.getpixel((FRAME_W // 2, 8))  # type: ignore[misc]
    assert r > 80
    assert r + g + b > 100
    assert r > g
    assert r > b
    # Всё фото на месте: синие углы исходника видны у краёв вписанного снимка.
    body_h = round(900 * (FRAME_W / 1600))
    top = (FRAME_H - body_h) // 2
    r, g, b = out.getpixel((40, top + 40))  # type: ignore[misc]
    assert b > 150
    assert b > r
    assert b > g
    r, g, b = out.getpixel((FRAME_W - 40, top + body_h - 40))  # type: ignore[misc]
    assert b > 150
    assert b > r
    assert b > g
    # Ширина занята целиком: увеличение «насколько позволяет ширина кадра».
    r, _g, _b = out.getpixel((8, FRAME_H // 2))  # type: ignore[misc]
    assert r > 80


def test_fit_tall_photo_keeps_whole_image_and_fills_sides() -> None:
    src = Image.new("RGB", (900, 2000), (30, 160, 40))
    _paint_corners(src, (220, 0, 200), size=200)
    buf = io.BytesIO()
    src.save(buf, "JPEG", quality=95)
    out = open_jpeg(fit_first_frame(buf.getvalue()))
    assert out.size == (FRAME_W, FRAME_H)
    r, g, b = out.getpixel((8, FRAME_H // 2))  # type: ignore[misc]
    assert g > 50
    assert r + g + b > 80
    body_w = round(900 * (FRAME_H / 2000))
    left = (FRAME_W - body_w) // 2
    r, g, b = out.getpixel((left + 40, 40))  # type: ignore[misc]
    assert r > 150
    assert b > 120


def test_fit_exact_ratio_has_no_margins() -> None:
    out = open_jpeg(fit_first_frame(jpeg(FRAME_W * 2, FRAME_H * 2, (10, 80, 200))))
    assert out.size == (FRAME_W, FRAME_H)
    _r, _g, b = out.getpixel((4, 4))  # type: ignore[misc]
    assert b > 140
    _r, _g, b = out.getpixel((FRAME_W // 2, FRAME_H // 2))  # type: ignore[misc]
    assert b > 140


def test_fit_photo_product_uses_three_by_four() -> None:
    out = open_jpeg(fit_first_frame(jpeg(1200, 800), (PHOTO_W, PHOTO_H)))
    assert out.size == (PHOTO_W, PHOTO_H)
    r, _g, _b = out.getpixel((PHOTO_W // 2, 4))  # type: ignore[misc]
    assert r > 80
