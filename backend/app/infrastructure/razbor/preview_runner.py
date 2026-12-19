"""Запуск бесплатного мини-разбора: локальный мок (без RouterAI) или боевой провайдер."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.application.config import AppConfig
from app.application.photos.storage import ObjectStorage
from app.application.razbor.free_preview import execute_preview
from app.infrastructure.config import get_settings
from app.infrastructure.photos.s3 import get_storage
from app.infrastructure.razbor import mock
from app.infrastructure.razbor.watermark import apply_preview_watermark

def run_free_preview(
    session: Session,
    preview_id: uuid.UUID,
    *,
    storage: ObjectStorage | None = None,
    settings: AppConfig | None = None,
) -> bool:
    s = settings or get_settings()
    st = storage or get_storage()

    if s.generation_provider == "routerai":
        assert s.routerai_api_key is not None
        from app.infrastructure.razbor.drawing import SeedreamDrawer
        from app.infrastructure.razbor.engine_adapter import RazborEngine
        from app.infrastructure.razbor.framing import prepare_for_draw

        key = s.routerai_api_key.get_secret_value()
        engine = RazborEngine(key)
        drawer = SeedreamDrawer(key)

        def draw_with_framing(photo: bytes, prompt: str) -> Any:
            source = prepare_for_draw(photo).data
            return drawer(source, prompt)

        return execute_preview(
            session,
            preview_id,
            storage=st,
            analyze_fn=engine.analyze,
            draw_fn=draw_with_framing,
            watermark_fn=apply_preview_watermark,
            settings=s,
        )

    return execute_preview(
        session,
        preview_id,
        storage=st,
        analyze_fn=mock.preview_analyze,
        draw_fn=mock.preview_draw,
        watermark_fn=apply_preview_watermark,
        settings=s,
    )


class ImmediateFreePreviewProcessor:
    """Синхронное выполнение для тестов (Environment.TEST)."""

    def __init__(self, session: Session, storage: ObjectStorage, settings: AppConfig) -> None:
        self._session = session
        self._storage = storage
        self._settings = settings

    def submit(self, preview_id: uuid.UUID) -> None:
        run_free_preview(
            self._session,
            preview_id,
            storage=self._storage,
            settings=self._settings,
        )


class CeleryFreePreviewProcessor:
    """Асинхронная постановка в очередь razbor (local и production)."""

    def submit(self, preview_id: uuid.UUID) -> None:
        from app.infrastructure.celery_app import process_free_preview

        process_free_preview.delay(str(preview_id))
