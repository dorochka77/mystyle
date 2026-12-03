"""Общий интерфейс генерации видео. Провайдера меняем настройкой, логика заказа одна."""

from dataclasses import dataclass
from typing import Protocol


class VideoProviderError(Exception):
    """Провайдер не ответил или ответил сбоем. Неизвестно, создана ли задача."""


class VideoRejectedError(Exception):
    """Провайдер отклонил запрос до генерации (неверные параметры, фото не принято). Не платный."""


class VideoBusyError(Exception):
    """У провайдера заняты все слоты. Задача не создана, можно повторить позже."""


@dataclass(frozen=True)
class VideoRequest:
    prompt: str
    image_jpeg: bytes | None  # legacy first-frame input
    duration_s: int
    resolution: str
    model: str
    images_jpeg: tuple[bytes, ...] = ()
    image_mode: str = "first_frame"
    # Временная ссылка на ролик-референс; модель скачивает его сама.
    reference_video_url: str | None = None
    # video — ролик, photo — картинка.
    kind: str = "video"
    # False — звук выключается параметром API (только у моделей, которые это умеют).
    audio: bool = True

    @property
    def images(self) -> tuple[bytes, ...]:
        return self.images_jpeg or ((self.image_jpeg,) if self.image_jpeg is not None else ())


@dataclass(frozen=True)
class VideoJob:
    id: str
    status: str  # pending | in_progress | completed | failed
    cost_kopecks: int = 0
    error: str | None = None


class VideoProvider(Protocol):
    name: str

    def submit(self, req: VideoRequest) -> VideoJob: ...

    def get(self, job_id: str) -> VideoJob: ...

    def download(self, job_id: str) -> bytes: ...


class InvalidVideoError(Exception):
    """The collected output does not satisfy the purchased video contract."""
