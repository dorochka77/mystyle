"""Concrete SQL queries; transaction decisions stay in application use cases."""

import uuid
from datetime import datetime

from sqlalchemy import case, func, select, update

from app.domain.catalog.entities import Product as ProductRecord
from app.domain.generation.entities import OrderVideo as OrderVideoRecord
from app.domain.generation.entities import SystemFlag as SystemFlagRecord
from app.domain.generation.entities import TemplateRun as TemplateRunRecord
from app.domain.orders.entities import Order as OrderRecord
from app.domain.photos.entities import Photo as PhotoRecord
from app.domain.razbor.entities import OrderReport as OrderReportRecord
from app.infrastructure.persistence.models import (
    Order,
    OrderReport,
    OrderVideo,
    Photo,
    Product,
    SystemFlag,
    Template,
    TemplateRun,
)
from app.infrastructure.photos.repo import SqlPhotoSources


class SqlRepository(SqlPhotoSources):
    def generation_cost_since(self, start: datetime) -> int | None:
        return self.session.scalar(
            select(func.coalesce(func.sum(OrderVideo.cost_kopecks), 0)).where(
                OrderVideo.updated_at >= start
            )
        )

    def template_run_cost_since(self, start: datetime) -> int | None:
        return self.session.scalar(
            select(func.coalesce(func.sum(TemplateRun.cost_kopecks), 0)).where(
                TemplateRun.created_at >= start
            )
        )

    def paid_orders(self) -> list[OrderRecord]:
        return list(
            self.session.scalars(
                select(Order)
                .where(Order.status == "paid")
                .order_by(Order.paid_at)
                .limit(100)
                .with_for_update(skip_locked=True)
            ).all()
        )

    def generation_id_for_order(self, order_id: uuid.UUID) -> uuid.UUID | None:
        return self.session.scalar(select(OrderVideo.id).where(OrderVideo.order_id == order_id))

    def claim_generation(self, generation_id: uuid.UUID, now: datetime) -> uuid.UUID | None:
        return self.session.scalar(
            update(OrderVideo)
            .where(OrderVideo.id == generation_id, OrderVideo.status == "queued")
            .values(status="submitting", attempts=OrderVideo.attempts + 1, submitted_at=now)
            .returning(OrderVideo.id)
        )

    def provider_available(self, provider: str, limit: int) -> bool:
        from app.infrastructure.generation.capacity import available

        return available(self.session, provider, limit)

    def active_order_videos(self) -> list[tuple[OrderVideoRecord, OrderRecord]]:
        rows = self.session.execute(
            select(OrderVideo, Order)
            .join(Order, Order.id == OrderVideo.order_id)
            .where(
                OrderVideo.status.in_(("queued", "submitting", "submission_unknown", "running")),
                Order.status.in_(("generating", "needs_review")),
            )
            .order_by(
                case((OrderVideo.status == "running", 0), else_=1),
                OrderVideo.created_at,
                OrderVideo.id,
            )
            .limit(50)
        ).all()
        return [(generation, order) for generation, order in rows]

    def generation_order(
        self, generation_id: uuid.UUID
    ) -> tuple[OrderVideoRecord, OrderRecord] | None:
        row = self.session.execute(
            select(OrderVideo, Order)
            .join(Order, Order.id == OrderVideo.order_id)
            .where(OrderVideo.id == generation_id)
        ).first()
        return (row[0], row[1]) if row else None

    def pending_ready_mail(self) -> list[uuid.UUID]:
        return list(
            self.session.scalars(
                select(OrderVideo.id)
                .where(OrderVideo.ready_mail_status == "pending")
                .order_by(OrderVideo.finished_at, OrderVideo.id)
                .limit(20)
            ).all()
        )

    def lock_ready_mail(
        self, generation_id: uuid.UUID
    ) -> tuple[OrderVideoRecord, OrderRecord] | None:
        row = self.session.execute(
            select(OrderVideo, Order)
            .join(Order, Order.id == OrderVideo.order_id)
            .where(OrderVideo.id == generation_id, OrderVideo.ready_mail_status == "pending")
            .with_for_update(of=OrderVideo, skip_locked=True)
            .execution_options(populate_existing=True)
        ).first()
        return (row[0], row[1]) if row else None

    def failed_orders_with_sources(self) -> list[OrderRecord]:
        return list(
            self.session.scalars(
                select(Order)
                .join(Photo, Photo.id == Order.photo_id)
                .where(Order.status == "failed", Photo.status != "purged")
                .limit(100)
            ).all()
        )

    def claim_admin_run(self, run_id: uuid.UUID) -> uuid.UUID | None:
        return self.session.scalar(
            update(TemplateRun)
            .where(TemplateRun.id == run_id, TemplateRun.status == "queued")
            .values(status="submitting")
            .returning(TemplateRun.id)
        )

    def running_admin_runs(self) -> list[TemplateRunRecord]:
        return list(
            self.session.scalars(
                select(TemplateRun)
                .where(TemplateRun.status == "running")
                .order_by(TemplateRun.created_at)
            ).all()
        )

    def next_admin_run(self) -> TemplateRunRecord | None:
        return self.session.scalars(
            select(TemplateRun)
            .where(TemplateRun.status == "queued")
            .order_by(TemplateRun.created_at)
        ).first()

    def get_photo(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> PhotoRecord | None:
        return self.session.get(
            Photo, identifier, with_for_update=with_for_update, populate_existing=populate_existing
        )

    def get_templaterun(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> TemplateRunRecord | None:
        return self.session.get(
            TemplateRun,
            identifier,
            with_for_update=with_for_update,
            populate_existing=populate_existing,
        )

    def get_systemflag(
        self, identifier: str, *, with_for_update: bool = False, populate_existing: bool = False
    ) -> SystemFlagRecord | None:
        return self.session.get(
            SystemFlag,
            identifier,
            with_for_update=with_for_update,
            populate_existing=populate_existing,
        )

    def slug_taken(self, slug: str) -> bool:
        return self.session.scalar(select(Product.id).where(Product.slug == slug)) is not None

    def add_product(self, record: ProductRecord) -> ProductRecord:
        return self._persist(record, Product)

    def add_generation(self, record: OrderVideoRecord) -> OrderVideoRecord:
        return self._persist(record, OrderVideo)

    def add_order_report(self, record: OrderReportRecord) -> OrderReportRecord:
        return self._persist(record, OrderReport)

    def lock_report_for_order(self, order_id: uuid.UUID) -> OrderReportRecord | None:
        return self.session.scalars(
            select(OrderReport).where(OrderReport.order_id == order_id).with_for_update()
        ).first()

    def delete_template(self, template_id: int) -> None:
        self.session.execute(
            update(TemplateRun)
            .where(TemplateRun.template_id == template_id)
            .values(template_id=None)
        )
        template = self.session.get(Template, template_id)
        if template is not None:
            self.session.delete(template)
