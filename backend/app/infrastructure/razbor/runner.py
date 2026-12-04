"""Сборка зависимостей разбора. Платные модели только при generation_provider=routerai."""

from app.application.razbor.service import Deps
from app.infrastructure.config import get_settings
from app.infrastructure.photos.s3 import get_storage
from app.infrastructure.razbor import mock


def build_deps() -> Deps:
    s = get_settings()
    storage = get_storage()

    def load_photo(photo_key: str) -> bytes:
        return storage.get(photo_key)

    def save_image(key: str, data: bytes) -> None:
        storage.put(key, data, "image/jpeg")

    if s.generation_provider == "routerai":
        assert s.routerai_api_key is not None
        from app.infrastructure.razbor.drawing import RECOLOR_MODEL, SeedreamDrawer
        from app.infrastructure.razbor.engine_adapter import RazborEngine

        key = s.routerai_api_key.get_secret_value()
        engine = RazborEngine(key)
        drawer = SeedreamDrawer(key)
        return Deps(
            load_photo=load_photo,
            check_photo=engine.check,
            analyze=engine.analyze,
            draw=drawer,
            save_image=save_image,
            max_parallel=6,
            recolor=SeedreamDrawer(key, model=RECOLOR_MODEL),
        )
    return Deps(
        load_photo=load_photo,
        check_photo=mock.check,
        analyze=mock.analyze,
        draw=mock.draw,
        save_image=save_image,
        max_parallel=2,
    )
