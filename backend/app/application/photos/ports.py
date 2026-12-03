"""Media persistence operations shared by upload, checkout, generation and retention."""

import uuid
from typing import Protocol

from app.application.transactions import Transaction
from app.domain.orders.entities import Order
from app.domain.photos.entities import Photo


class PhotoSources(Transaction, Protocol):
    def lock_photos(self, identifiers: list[uuid.UUID]) -> dict[uuid.UUID, Photo]: ...
    def order_bindings(self, order: Order) -> list[tuple[str, uuid.UUID]]: ...
    def run_bindings(self, run_id: uuid.UUID) -> list[tuple[str, uuid.UUID]]: ...


class PhotoRepo(PhotoSources, Protocol):
    def lock_upload(self, upload_id: uuid.UUID) -> None: ...
    def add(self, photo: Photo) -> Photo: ...
    def get(self, photo_id: uuid.UUID) -> Photo | None: ...
