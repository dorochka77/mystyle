"""Use-case persistence contract; no SQLAlchemy dependency."""

import uuid
from datetime import datetime
from typing import Protocol

from app.application.photos.ports import PhotoSources
from app.domain.auth.entities import User as UserRecord
from app.domain.catalog.entities import Product as ProductRecord
from app.domain.generation.entities import OrderVideo as OrderVideoRecord
from app.domain.orders.entities import Order as OrderRecord
from app.domain.orders.entities import OrderPhoto as OrderPhotoRecord
from app.domain.payments.entities import PaymentAttempt as PaymentAttemptRecord
from app.domain.razbor.entities import OrderReport as OrderReportRecord


class Repository(PhotoSources, Protocol):
    def last_attempt(self, order_id: uuid.UUID) -> PaymentAttemptRecord | None: ...
    def attempt_by_provider_payment_id(self, payment_id: str) -> PaymentAttemptRecord | None: ...
    def pending_payment_ids(self, since: datetime) -> list[str]: ...
    def matching_order(
        self, user_id: uuid.UUID, media_hash: str, product: ProductRecord, prompt: str, gift: bool
    ) -> OrderRecord | None: ...
    def free_order(
        self, user_id: uuid.UUID, media_hash: str, product: ProductRecord, prompt: str
    ) -> OrderRecord | None: ...
    def generation_for_order(self, order_id: uuid.UUID) -> OrderVideoRecord | None: ...
    def report_for_order(
        self, order_id: uuid.UUID, with_for_update: bool = False
    ) -> OrderReportRecord | None: ...
    def sale_product(self, slug: str) -> ProductRecord | None: ...
    def customer_orders(
        self, user_id: uuid.UUID, limit: int, offset: int
    ) -> tuple[list[OrderRecord], int]: ...
    def shared_order(self, token: str) -> OrderRecord | None: ...
    def get_paymentattempt(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> PaymentAttemptRecord | None: ...
    def get_user(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> UserRecord | None: ...
    def get_order(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> OrderRecord | None: ...
    def add_paymentattempt(self, record: PaymentAttemptRecord) -> PaymentAttemptRecord: ...
    def add_orderphoto(self, record: OrderPhotoRecord) -> OrderPhotoRecord: ...
    def add_order(self, record: OrderRecord) -> OrderRecord: ...
