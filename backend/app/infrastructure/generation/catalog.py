"""Сборка адаптера каталога для выбранного режима, без платных вызовов."""

from app.domain.generation.models import VideoModel
from app.infrastructure.config import get_settings
from app.infrastructure.generation.routerai_models import routerai_models


def video_models() -> tuple[VideoModel, ...]:
    settings = get_settings()
    if settings.generation_provider == "routerai":
        return routerai_models()
    # Это возможности локальной заглушки, НЕ утверждение о моделях RouterAI.
    return (
        VideoModel(
            id="stub/video",
            name="Локальная заглушка ролика — без ИИ и списаний",
            durations=tuple(range(3, 16)),
            resolutions=("360p", "720p", "1080p"),
            aspect_ratios=("9:16",),
            frame_types=("first_frame", "last_frame"),
            supports_text=True,
            supports_references=True,
            max_image_references=10,
            supports_video_input=True,
            generates_audio=True,
            silenceable=True,
        ),
        VideoModel(
            id="stub/photo",
            name="Локальная заглушка картинки — без ИИ и списаний",
            kind="photo",
            durations=(),
            resolutions=("2K",),
            aspect_ratios=("3:4",),
            supports_text=True,
            supports_references=True,
            max_image_references=10,
        ),
    )
