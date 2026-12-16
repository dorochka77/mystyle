"""SQL-запросы разбора; решения о транзакциях принимает сценарий."""

import uuid
from datetime import datetime

from sqlalchemy import select, update

from app.domain.orders.entities import Order as OrderRecord
from app.domain.photos.entities import Photo as PhotoRecord
from app.domain.razbor.entities import COLORS_QUEUED, COLORS_RUNNING, MAKEUP_MAP
from app.domain.razbor.entities import OrderReport as OrderReportRecord
from app.infrastructure.persistence.models import Order, OrderReport, Photo
from app.infrastructure.persistence.transactions import SqlTransaction


class SqlRepository(SqlTransaction):
    def queued_report_ids(self) -> list[uuid.UUID]:
        return list(
            self.session.scalars(
                select(OrderReport.id)
                .where(OrderReport.status.in_(("queued", "running")))
                .order_by(OrderReport.created_at, OrderReport.id)
            ).all()
        )

    def regen_report_ids(self) -> list[uuid.UUID]:
        """Готовые разборы, у которых клиент ждёт перерисовку картинки."""
        rows = self.session.execute(
            select(OrderReport.id, OrderReport.regen_queue).where(
                OrderReport.status == "succeeded",
                OrderReport.purged_at.is_(None),
                OrderReport.regen_queue.is_not(None),
            )
        ).all()
        return [rid for rid, queue in rows if queue]

    def colors_report_ids(self) -> list[uuid.UUID]:
        """Разборы с оплаченной доплатой «в других цветах», которую ещё не дорисовали."""
        rows = self.session.execute(
            select(OrderReport.id, OrderReport.color_sets).where(
                OrderReport.status == "succeeded",
                OrderReport.purged_at.is_(None),
                OrderReport.color_sets.is_not(None),
            )
        ).all()
        return [
            rid
            for rid, sets in rows
            if any(e.get("status") in (COLORS_QUEUED, COLORS_RUNNING) for e in sets or [])
        ]

    def map_candidate_ids(self) -> list[uuid.UUID]:
        rows = self.session.execute(
            select(OrderReport.id, OrderReport.image_keys, OrderReport.report)
            .where(OrderReport.status == "succeeded", OrderReport.purged_at.is_(None))
            .order_by(OrderReport.finished_at.desc())
        ).all()
        return [
            rid
            for rid, keys, report in rows
            if MAKEUP_MAP not in (keys or {})
            and isinstance(report, dict)
            and report.get("looks")
            and not report.get("makeup_map_tried")
        ]

    def get_order(self, identifier: uuid.UUID) -> OrderRecord | None:
        return self.session.get(Order, identifier, with_for_update=True)

    def claim_report(self, report_id: uuid.UUID) -> uuid.UUID | None:
        return self.session.scalar(
            update(OrderReport)
            .where(OrderReport.id == report_id, OrderReport.status == "queued")
            .values(status="running", attempts=OrderReport.attempts + 1)
            .returning(OrderReport.id)
        )

    def report_order(self, report_id: uuid.UUID) -> tuple[OrderReportRecord, OrderRecord] | None:
        row = self.session.execute(
            select(OrderReport, Order)
            .join(Order, Order.id == OrderReport.order_id)
            .where(OrderReport.id == report_id)
            .with_for_update(of=OrderReport)
        ).first()
        return None if row is None else (row[0], row[1])

    def get_photo(self, identifier: uuid.UUID) -> PhotoRecord | None:
        return self.session.get(Photo, identifier)

    def requeue_stale(self, before: datetime) -> int:
        """Разбор, который завис в работе после падения воркера, снова встаёт в очередь."""
        ids = self.session.scalars(
            update(OrderReport)
            .where(OrderReport.status == "running", OrderReport.updated_at < before)
            .values(status="queued")
            .returning(OrderReport.id)
        ).all()
        return len(ids)

    def running_report_ids(self, before: datetime) -> list[uuid.UUID]:
        """Разборы в работе, которые не обновлялись с указанного времени."""
        return list(
            self.session.scalars(
                select(OrderReport.id).where(
                    OrderReport.status == "running", OrderReport.updated_at < before
                )
            ).all()
        )

    def requeue_running(self, report_id: uuid.UUID) -> None:
        self.session.execute(
            update(OrderReport)
            .where(OrderReport.id == report_id, OrderReport.status == "running")
            .values(status="queued")
        )
