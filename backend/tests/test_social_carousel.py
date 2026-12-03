"""Карусель для публикации фототовара: пять отдельных JPEG, без архива."""

import io

from PIL import Image

from app.infrastructure.generation.carousel import (
    CAROUSEL_SLIDE_COUNT,
    SOCIAL_H,
    SOCIAL_W,
    render_carousel,
)


def _portrait(color: tuple[int, int, int] = (20, 180, 80)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (720, 960), color).save(buf, "JPEG", quality=95)
    return buf.getvalue()


def test_render_makes_five_full_frame_jpegs() -> None:
    slides = render_carousel(_portrait(), title="Портрет из 90-х", price_kopecks=9000)
    assert len(slides) == CAROUSEL_SLIDE_COUNT
    sizes = set()
    for data in slides:
        image = Image.open(io.BytesIO(data))
        assert image.format == "JPEG"
        assert image.size == (SOCIAL_W, SOCIAL_H)
        sizes.add(data)
    assert len(sizes) == CAROUSEL_SLIDE_COUNT


def test_hero_slide_keeps_source_color_in_the_upper_frame() -> None:
    first = Image.open(
        io.BytesIO(render_carousel(_portrait(), title="Портрет", price_kopecks=9000)[0])
    )
    # Верх кадра — исходный зелёный фон, внизу затемнение под надпись.
    top = first.getpixel((SOCIAL_W // 2, 80))
    bottom = first.getpixel((SOCIAL_W // 2, 1700))
    assert top[1] > 140
    assert bottom[1] < top[1] // 2
