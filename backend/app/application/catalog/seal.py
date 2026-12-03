"""Запечатывание товара: готовый пример в хранилище, шаблон становится выключенным товаром."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.domain.catalog.entities import Product
from app.domain.generation.photo import extension, image_type


class ProductWriter(Protocol):
    def slug_taken(self, slug: str) -> bool: ...
    def add_product(self, record: Product) -> Product: ...
    def flush(self) -> None: ...


@dataclass(frozen=True)
class ExampleMedia:
    """Как положить пример, обложку и превью в хранилище."""

    save_file: Callable[[str, bytes], None]
    save_image: Callable[[str, bytes], None]
    extract_poster: Callable[[bytes], bytes]
    photo_poster: Callable[[bytes], bytes]
    save_preview: Callable[[str, bytes], None] | None = None
    probe_duration: Callable[[bytes], float] | None = None


def unique_slug(writer: ProductWriter, base: str) -> str:
    slug, n = base, 1
    while writer.slug_taken(slug):
        n += 1
        slug = f"{base[:60]}-{n}"
    return slug


def store_example(*, token: str, data: bytes, media: ExampleMedia) -> tuple[str, str]:
    kind = image_type(data)
    result_key = f"examples/{token}.{extension(kind)}" if kind else f"examples/{token}.mp4"
    poster_key = f"posters/{token}.jpg"
    media.save_file(result_key, data)
    if kind:
        media.save_image(poster_key, media.photo_poster(data))
    else:
        media.save_image(poster_key, media.extract_poster(data))
        if media.save_preview is not None:
            media.save_preview(poster_key, data)
    return result_key, poster_key


def seal_product(
    writer: ProductWriter,
    *,
    slug: str,
    title: str,
    description: str,
    prompt: str,
    price_kopecks: int,
    generation: dict[str, object],
    fields: list[dict[str, object]] | None,
    duration_s: int,
    data: bytes,
    snapshot: dict[str, object],
    media: ExampleMedia,
    created_at: datetime | None = None,
) -> Product:
    """Создаёт выключенный товар с загруженным или сгенерированным примером."""
    token = secrets.token_hex(12)
    result_key, poster_key = store_example(token=token, data=data, media=media)
    product = writer.add_product(
        Product(
            slug=unique_slug(writer, slug),
            title=title,
            description=description,
            prompt=prompt,
            sort_order=0,
            is_active=False,
            generation_config=generation,
            duration_s=duration_s,
            price_kopecks=price_kopecks,
            example_video_s3_key=result_key,
            poster_s3_key=poster_key,
            example_snapshot=snapshot,
            fields=fields,
            created_at=created_at or datetime.now(UTC),
        )
    )
    writer.flush()
    return product
