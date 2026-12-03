"""Исполнители подтверждения фото: сразу в процессе или задача в очереди."""

import uuid

from app.application.config import AppConfig
from app.application.photos.ports import PhotoRepo
from app.application.photos.service import process_accepted_upload
from app.application.photos.storage import ObjectStorage


class ImmediatePhotoProcessor:
    def submit(
        self,
        upload_id: uuid.UUID,
        repo: PhotoRepo,
        storage: ObjectStorage,
        settings: AppConfig,
    ) -> None:
        process_accepted_upload(repo, storage, upload_id, settings)


class CeleryPhotoProcessor:
    def submit(
        self,
        upload_id: uuid.UUID,
        repo: PhotoRepo,
        storage: ObjectStorage,
        settings: AppConfig,
    ) -> None:
        del repo, storage, settings
        from app.infrastructure.celery_app import process_photo_upload

        process_photo_upload.delay(str(upload_id))
