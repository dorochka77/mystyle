"""Хранение записей о фото."""

import uuid

from sqlalchemy import func, select

from app.domain.orders.entities import Order as OrderRecord
from app.domain.photos.entities import Photo as PhotoRecord
from app.infrastructure.persistence.models import OrderPhoto, Photo, TemplateRunPhoto
from app.infrastructure.persistence.transactions import SqlTransaction


class SqlPhotoSources(SqlTransaction):
    def lock_photos(self, identifiers: list[uuid.UUID]) -> dict[uuid.UUID, PhotoRecord]:
        if not identifiers:
            return {}
        return {
            p.id: p
            for p in self.session.scalars(
                select(Photo)
                .where(Photo.id.in_(identifiers))
                .order_by(Photo.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        }

    def order_bindings(self, order: OrderRecord) -> list[tuple[str, uuid.UUID]]:
        rows = self.session.execute(
            select(OrderPhoto.field_key, OrderPhoto.photo_id)
            .where(OrderPhoto.order_id == order.id)
            .order_by(OrderPhoto.position)
        ).all()
        if rows:
            return [(key, identifier) for key, identifier in rows]
        return [("photo", order.photo_id)] if order.photo_id else []

    def run_bindings(self, run_id: uuid.UUID) -> list[tuple[str, uuid.UUID]]:
        return [
            (key, identifier)
            for key, identifier in self.session.execute(
                select(TemplateRunPhoto.field_key, TemplateRunPhoto.photo_id)
                .where(TemplateRunPhoto.run_id == run_id)
                .order_by(TemplateRunPhoto.position)
            )
        ]


class SqlPhotoRepo(SqlPhotoSources):
    def lock_upload(self, upload_id: uuid.UUID) -> None:
        # Serialize the absent-row case too. Same deterministic photo id on every retry.
        if self.session.get_bind().dialect.name == "postgresql":
            key = int.from_bytes(upload_id.bytes[:8], "big", signed=True)
            self.session.execute(select(func.pg_advisory_xact_lock(key)))

    def add(self, photo: PhotoRecord) -> PhotoRecord:
        return self._persist(photo, Photo)

    def get(self, photo_id: uuid.UUID) -> PhotoRecord | None:
        return self.session.get(Photo, photo_id)
