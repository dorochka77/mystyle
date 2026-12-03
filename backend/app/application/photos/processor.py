"""Как подтверждение фото выполняется: сразу в тестах или через очередь на проде."""

import uuid
from typing import Protocol

from app.application.config import AppConfig
from app.application.photos.ports import PhotoRepo
from app.application.photos.storage import ObjectStorage


class PhotoProcessor(Protocol):
    def submit(
        self,
        upload_id: uuid.UUID,
        repo: PhotoRepo,
        storage: ObjectStorage,
        settings: AppConfig,
    ) -> None: ...
