"""Что сценарию разбора нужно от хранилища данных."""

import uuid
from typing import Protocol

from app.domain.orders.entities import Order as OrderRecord
from app.domain.photos.entities import Photo as PhotoRecord
from app.domain.razbor.entities import OrderReport as OrderReportRecord


class Repository(Protocol):
    def commit(self) -> None: ...
    def queued_report_ids(self) -> list[uuid.UUID]: ...
    def regen_report_ids(self) -> list[uuid.UUID]: ...
    def claim_report(self, report_id: uuid.UUID) -> uuid.UUID | None:
        """queued → running под защитой от двойного запуска; None — уже занят."""
        ...

    def report_order(
        self, report_id: uuid.UUID
    ) -> tuple[OrderReportRecord, OrderRecord] | None: ...
    def get_photo(self, identifier: uuid.UUID) -> PhotoRecord | None: ...
