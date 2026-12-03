"""Каталог и проверка конкретного рецепта перед публикацией или запуском."""

from typing import Protocol

from app.domain.errors import RejectedError
from app.domain.generation.models import VideoModel


class ModelCatalog(Protocol):
    def __call__(self) -> tuple[VideoModel, ...]: ...


def selected_model(catalog: ModelCatalog, model_id: str) -> VideoModel:
    model = next((model for model in catalog() if model.id == model_id), None)
    if model is None:
        raise RejectedError("video_model_not_found")
    return model
