"""Сборка зависимостей разбора. Платные модели только при generation_provider=routerai."""

import io

from PIL import Image
from sqlalchemy.orm import Session

from app.application.razbor.service import Deps
from app.application.retention.service import purge_order_sources
from app.domain.orders.entities import Order
from app.infrastructure.config import get_settings
from app.infrastructure.photos.s3 import get_storage
from app.infrastructure.razbor import mock
from app.infrastructure.retention.repository import SqlRepository as RetentionRepository

PORTRAIT_SIDE = 1200


def make_portrait(data: bytes) -> bytes:
    """Копия лица для PDF: не больше 1200 px по длинной стороне, JPEG без метаданных."""
    with Image.open(io.BytesIO(data)) as im:
        rgb = im.convert("RGB")
    rgb.thumbnail((PORTRAIT_SIDE, PORTRAIT_SIDE))
    out = io.BytesIO()
    rgb.save(out, "JPEG", quality=88)
    return out.getvalue()


def build_deps(session: Session) -> Deps:
    s = get_settings()
    storage = get_storage()

    def load_photo(photo_key: str) -> bytes:
        return storage.get(photo_key)

    def save_image(key: str, data: bytes) -> None:
        storage.put(key, data, "image/jpeg")

    def cleanup_sources(order: Order) -> None:
        # Исходное фото удаляем сразу после разбора, удачного или нет.
        purge_order_sources(RetentionRepository(session), order, storage.delete)

    if s.generation_provider == "routerai":
        assert s.routerai_api_key is not None
        from app.infrastructure.razbor.drawing import RECOLOR_MODEL, SeedreamDrawer
        from app.infrastructure.razbor.engine_adapter import RazborEngine

        key = s.routerai_api_key.get_secret_value()
        engine = RazborEngine(key)
        drawer = SeedreamDrawer(key)
        from app.infrastructure.razbor.wish_llm import make_complete

        return Deps(
            load_photo=load_photo,
            check_photo=engine.check,
            analyze=engine.analyze,
            draw=drawer,
            save_image=save_image,
            max_parallel=12,
            recolor=SeedreamDrawer(key, model=RECOLOR_MODEL),
            cleanup_sources=cleanup_sources,
            make_portrait=make_portrait,
            wish_complete=make_complete(key),
        )
    return Deps(
        load_photo=load_photo,
        check_photo=mock.check,
        analyze=mock.analyze,
        draw=mock.draw,
        save_image=save_image,
        max_parallel=2,
        cleanup_sources=cleanup_sources,
        make_portrait=make_portrait,
    )
