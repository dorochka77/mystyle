"""Баннер сайта на фото для соцсетей: место сверху и формат файла."""

import io

from PIL import Image

from app.infrastructure.generation.media import SOCIAL_BANNER_TOP, SOCIAL_W, SocialBanner


def _photo(width: int = 720, height: int = 960, color=(20, 180, 80)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, "JPEG", quality=95)
    return buf.getvalue()


def test_banner_sits_near_the_top_not_mid_frame() -> None:
    assert SOCIAL_BANNER_TOP == 56


def test_image_gets_jpeg_with_banner_near_top() -> None:
    branded = SocialBanner().image(_photo())
    out = Image.open(io.BytesIO(branded))
    assert out.format == "JPEG"
    assert out.size == (SOCIAL_W, 1440)
    # Над баннером остаётся исходный цвет кадра; на строке баннера — уже не он.
    gap = out.getpixel((SOCIAL_W // 2, 20))
    on_banner = out.getpixel((SOCIAL_W // 2, SOCIAL_BANNER_TOP + 80))
    assert gap[1] > 140  # зелёный фон
    assert on_banner[1] < 80
