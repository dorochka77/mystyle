"""Concrete SQL queries; transaction decisions stay in application use cases."""

import uuid
from datetime import datetime

from sqlalchemy import delete, exists, func, null, or_, select, update

from app.domain.generation.entities import OrderVideo as OrderVideoRecord
from app.domain.generation.entities import TemplateRun as TemplateRunRecord
from app.domain.orders.entities import Order as OrderRecord
from app.domain.photos.entities import Photo as PhotoRecord
from app.domain.razbor.entities import FreePreview as FreePreviewRecord
from app.domain.razbor.entities import OrderReport as OrderReportRecord
from app.domain.retention.policy import DONE, PURGED, UNPAID_KEEP, VIDEO_KEEP
from app.infrastructure.persistence.models import (
    FreePreview,
    LoginChallenge,
    Order,
    OrderPhoto,
    OrderReport,
    OrderVideo,
    PaymentAttempt,
    Photo,
    TemplateRun,
    TemplateRunPhoto,
)
from app.infrastructure.photos.repo import SqlPhotoSources


class SqlRepository(SqlPhotoSources):
    def razbor_results_due(self, cutoff: datetime, limit: int) -> list[OrderReportRecord]:
        """Завершённые разборы старше срока, у которых ещё лежат картинки или текст."""
        return list(
            self.session.scalars(
                select(OrderReport)
                .where(
                    OrderReport.status.in_(("succeeded", "failed")),
                    func.coalesce(OrderReport.finished_at, OrderReport.created_at) <= cutoff,
                    OrderReport.purged_at.is_(None),
                )
                .order_by(OrderReport.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )

    def free_previews_due(self, cutoff: datetime, limit: int) -> list[FreePreviewRecord]:
        """Бесплатные мини-разборы старше срока, у которых ещё остались картинка или данные."""
        return list(
            self.session.scalars(
                select(FreePreview)
                .where(
                    func.coalesce(FreePreview.finished_at, FreePreview.created_at) <= cutoff,
                    or_(
                        FreePreview.image_key.is_not(None),
                        FreePreview.report.is_not(None),
                        FreePreview.face_embedding.is_not(None),
                    ),
                )
                .order_by(FreePreview.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )

    def clear_free_preview_embeddings(self) -> int:
        """Стирает устаревшие векторы лиц в free_previews, оставшиеся от старых версий."""
        res = self.session.execute(
            update(FreePreview)
            .where(FreePreview.face_embedding.is_not(None))
            .values(face_embedding=null())
        )
        return int(res.rowcount or 0)

    def clear_free_preview_data(self, preview_id: uuid.UUID) -> None:
        """Очищает S3-ключ, текст и вектор лица реальным SQL NULL."""
        self.session.execute(
            update(FreePreview)
            .where(FreePreview.id == preview_id)
            .values(image_key=None, report=null(), face_embedding=null())
        )

    def orders_for_photo(self, identifier: uuid.UUID) -> list[OrderRecord]:
        return list(
            self.session.scalars(
                select(Order).where(
                    or_(
                        Order.photo_id == identifier,
                        Order.id.in_(
                            select(OrderPhoto.order_id).where(OrderPhoto.photo_id == identifier)
                        ),
                    )
                )
            )
        )

    def payment_open(self, order_id: uuid.UUID) -> bool:
        return (
            self.session.scalar(
                select(PaymentAttempt.id)
                .where(
                    PaymentAttempt.order_id == order_id,
                    PaymentAttempt.status.in_(
                        ("created", "pending", "unknown", "succeeded", "needs_review")
                    ),
                )
                .limit(1)
            )
            is not None
        )

    def generation_for_order(self, order_id: uuid.UUID) -> OrderVideoRecord | None:
        return self.session.scalar(select(OrderVideo).where(OrderVideo.order_id == order_id))

    def active_admin_use(self, photo_id: uuid.UUID) -> uuid.UUID | None:
        return self.session.scalar(
            select(TemplateRun.id)
            .where(
                TemplateRun.id.in_(
                    select(TemplateRunPhoto.run_id).where(TemplateRunPhoto.photo_id == photo_id)
                ),
                TemplateRun.status.not_in(("succeeded", "failed")),
            )
            .limit(1)
        )

    def unattached_photos_due(self, now: datetime, limit: int) -> list[PhotoRecord]:
        linked_order = exists().where(Order.photo_id == Photo.id)
        linked_binding = exists().where(OrderPhoto.photo_id == Photo.id)
        linked_admin = exists().where(TemplateRunPhoto.photo_id == Photo.id)
        photos = self.session.scalars(
            select(Photo)
            .where(Photo.expires_at <= now, ~linked_order, ~linked_binding, ~linked_admin)
            .order_by(Photo.expires_at, Photo.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        return list(photos)

    def admin_binding_exists(self, photo_id: uuid.UUID) -> bool:
        return (
            self.session.scalar(
                select(TemplateRunPhoto.run_id)
                .where(TemplateRunPhoto.photo_id == photo_id)
                .limit(1)
            )
            is not None
        )

    def delete_photo(self, photo: PhotoRecord) -> None:
        self.session.delete(photo)

    def delete_challenges_before(self, cutoff: datetime) -> int:
        from typing import cast

        from sqlalchemy import CursorResult

        result = cast(
            "CursorResult[tuple[()]]",
            self.session.execute(delete(LoginChallenge).where(LoginChallenge.created_at <= cutoff)),
        )
        return int(result.rowcount or 0)

    def orders_due(self, now: datetime, cursor: uuid.UUID | None, limit: int) -> list[OrderRecord]:
        linked_ids = (
            select(OrderPhoto.photo_id).where(OrderPhoto.order_id == Order.id).correlate(Order)
        )
        sources_left = exists(
            select(Photo.id)
            .where(
                Photo.status != PURGED, or_(Photo.id == Order.photo_id, Photo.id.in_(linked_ids))
            )
            .correlate(Order)
        )
        video_due = exists(
            select(OrderVideo.id)
            .where(
                OrderVideo.order_id == Order.id,
                OrderVideo.video_s3_key.is_not(None),
                func.coalesce(OrderVideo.finished_at, Order.paid_at, Order.created_at)
                <= now - VIDEO_KEEP,
            )
            .correlate(Order)
        )
        query = (
            select(Order)
            .where(
                or_(
                    Order.status.in_(DONE) & (sources_left | video_due),
                    (Order.status == "awaiting_payment")
                    & (Order.created_at <= now - UNPAID_KEEP)
                    & sources_left,
                )
            )
            .order_by(Order.id)
            .limit(limit)
        )
        if cursor is not None:
            query = query.where(Order.id > cursor)
        orders = self.session.scalars(query).all()
        return list(orders)

    def completed_runs_with_sources(
        self, cursor: uuid.UUID | None, limit: int
    ) -> list[TemplateRunRecord]:
        query = (
            select(TemplateRun)
            .where(
                TemplateRun.status.in_(("succeeded", "failed")),
                TemplateRun.source_purged.is_(False),
            )
            .order_by(TemplateRun.id)
            .limit(limit)
        )
        if cursor is not None:
            query = query.where(TemplateRun.id > cursor)
        runs = self.session.scalars(query).all()
        return list(runs)

    def expired_admin_videos(self, cutoff: datetime, limit: int) -> list[TemplateRunRecord]:
        return list(
            self.session.scalars(
                select(TemplateRun)
                .where(
                    TemplateRun.status.in_(("succeeded", "failed")),
                    TemplateRun.video_s3_key.is_not(None),
                    func.coalesce(TemplateRun.finished_at, TemplateRun.created_at) <= cutoff,
                )
                .order_by(TemplateRun.created_at, TemplateRun.id)
                .limit(limit)
            ).all()
        )
