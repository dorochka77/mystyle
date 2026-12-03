"""SQL-хранилище возвратов."""

import uuid

from sqlalchemy import select

from app.domain.orders.entities import Order as OrderRecord
from app.domain.payments.entities import PaymentAttempt as PaymentAttemptRecord
from app.domain.payments.entities import Refund as RefundRecord
from app.infrastructure.persistence.models import Order, PaymentAttempt, Refund
from app.infrastructure.persistence.transactions import SqlTransaction


class SqlRefundRepository(SqlTransaction):
    def lock_order(self, order_id: uuid.UUID) -> OrderRecord | None:
        return self.session.get(Order, order_id, with_for_update=True, populate_existing=True)

    def succeeded_attempt(self, order_id: uuid.UUID) -> PaymentAttemptRecord | None:
        return self.session.scalars(
            select(PaymentAttempt).where(
                PaymentAttempt.order_id == order_id, PaymentAttempt.status == "succeeded"
            )
        ).first()

    def refund_for_order(self, order_id: uuid.UUID) -> RefundRecord | None:
        return self.session.scalars(
            select(Refund)
            .where(Refund.order_id == order_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()

    def refund_by_provider_id(self, refund_id: str) -> RefundRecord | None:
        return self.session.scalars(
            select(Refund).where(Refund.provider_refund_id == refund_id)
        ).first()

    def attempt_by_provider_payment_id(self, payment_id: str) -> PaymentAttemptRecord | None:
        return self.session.scalars(
            select(PaymentAttempt).where(PaymentAttempt.provider_payment_id == payment_id)
        ).first()

    def add_refund(self, refund: RefundRecord) -> RefundRecord:
        row = self._persist(refund, Refund)
        self.session.flush()
        return row
