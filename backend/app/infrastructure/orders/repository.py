"""Concrete SQL queries; transaction decisions stay in application use cases."""

import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.domain.auth.entities import User as UserRecord
from app.domain.catalog.entities import Product as ProductRecord
from app.domain.generation.entities import OrderVideo as OrderVideoRecord
from app.domain.orders.entities import Order as OrderRecord
from app.domain.orders.entities import OrderPhoto as OrderPhotoRecord
from app.domain.payments.entities import PaymentAttempt as PaymentAttemptRecord
from app.domain.razbor.entities import OrderReport as OrderReportRecord
from app.infrastructure.catalog.repo import on_sale
from app.infrastructure.persistence.models import (
    Order,
    OrderPhoto,
    OrderReport,
    OrderVideo,
    PaymentAttempt,
    Product,
    User,
)
from app.infrastructure.photos.repo import SqlPhotoSources


class SqlRepository(SqlPhotoSources):
    def last_attempt(self, order_id: uuid.UUID) -> PaymentAttemptRecord | None:
        stmt = (
            select(PaymentAttempt)
            .where(PaymentAttempt.order_id == order_id)
            .order_by(PaymentAttempt.sequence.desc())
        )
        return self.session.scalars(stmt).first()

    def attempt_by_provider_payment_id(self, payment_id: str) -> PaymentAttemptRecord | None:
        return self.session.scalars(
            select(PaymentAttempt).where(PaymentAttempt.provider_payment_id == payment_id)
        ).first()

    def pending_payment_ids(self, since: datetime) -> list[str]:
        ids = self.session.scalars(
            select(PaymentAttempt.provider_payment_id).where(
                PaymentAttempt.status.in_(("pending", "unknown")),
                PaymentAttempt.provider_payment_id.is_not(None),
                PaymentAttempt.created_at >= since,
            )
        ).all()
        return [i for i in ids if i]

    def matching_order(
        self, user_id: uuid.UUID, media_hash: str, product: ProductRecord, prompt: str, gift: bool
    ) -> OrderRecord | None:
        return self.session.scalars(
            select(Order)
            .where(
                Order.user_id == user_id,
                Order.media_fingerprint == media_hash,
                Order.product_id == product.id,
                Order.duration_s == product.duration_s,
                Order.amount_kopecks == product.price_kopecks,
                # Другая дата или текст — другой ролик, значит и другой заказ.
                Order.prompt == prompt,
                Order.gift_from.is_not(None) if gift else Order.gift_from.is_(None),
            )
            .order_by(Order.created_at.desc(), Order.id.desc())
        ).first()

    def free_order(
        self, user_id: uuid.UUID, media_hash: str, product: ProductRecord, prompt: str
    ) -> OrderRecord | None:
        """Уже запущенный бесплатный разбор этого аккаунта по тому же фото и пожеланиям."""
        return self.session.scalars(
            select(Order)
            .where(
                Order.user_id == user_id,
                Order.media_fingerprint == media_hash,
                Order.product_id == product.id,
                Order.prompt == prompt,
                Order.amount_kopecks == 0,
                Order.paid_at.is_not(None),
                Order.status.not_in(("failed", "canceled", "refunded")),
            )
            .order_by(Order.created_at.desc(), Order.id.desc())
        ).first()

    def generation_for_order(self, order_id: uuid.UUID) -> OrderVideoRecord | None:
        return self.session.scalars(
            select(OrderVideo).where(OrderVideo.order_id == order_id)
        ).first()

    def report_for_order(
        self, order_id: uuid.UUID, with_for_update: bool = False
    ) -> OrderReportRecord | None:
        query = select(OrderReport).where(OrderReport.order_id == order_id)
        if with_for_update:
            query = query.with_for_update()
        return self.session.scalars(query).first()

    def sale_product(self, slug: str) -> ProductRecord | None:
        return self.session.scalars(
            select(Product).where(
                Product.slug == slug,
                *on_sale(),
            )
        ).first()

    def customer_orders(
        self, user_id: uuid.UUID, limit: int, offset: int
    ) -> tuple[list[OrderRecord], int]:
        statement = select(Order).where(Order.user_id == user_id)
        total = self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows: list[OrderRecord] = list(
            self.session.scalars(
                statement.order_by(Order.created_at.desc(), Order.id.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        return rows, int(total)

    def shared_order(self, token: str) -> OrderRecord | None:
        return self.session.scalars(select(Order).where(Order.share_token == token)).first()

    def get_paymentattempt(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> PaymentAttemptRecord | None:
        return self.session.get(
            PaymentAttempt,
            identifier,
            with_for_update=with_for_update,
            populate_existing=populate_existing,
        )

    def get_user(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> UserRecord | None:
        return self.session.get(
            User, identifier, with_for_update=with_for_update, populate_existing=populate_existing
        )

    def get_product(
        self, identifier: int, *, with_for_update: bool = False, populate_existing: bool = False
    ) -> ProductRecord | None:
        return self.session.get(
            Product,
            identifier,
            with_for_update=with_for_update,
            populate_existing=populate_existing,
        )

    def get_order(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> OrderRecord | None:
        return self.session.get(
            Order, identifier, with_for_update=with_for_update, populate_existing=populate_existing
        )

    def add_paymentattempt(self, record: PaymentAttemptRecord) -> PaymentAttemptRecord:
        return self._persist(record, PaymentAttempt)

    def add_orderphoto(self, record: OrderPhotoRecord) -> OrderPhotoRecord:
        return self._persist(record, OrderPhoto)

    def add_order(self, record: OrderRecord) -> OrderRecord:
        return self._persist(record, Order)
