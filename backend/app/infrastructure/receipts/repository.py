"""SQL persistence for the NPD receipt outbox and encrypted tax session."""

import uuid
from datetime import datetime

from sqlalchemy import and_, or_, select

from app.application.receipts.service import (
    ACTIVE_RECEIPT,
    CANCEL_DONE,
    CANCEL_PENDING,
    CANCEL_RECONCILE,
    CANCEL_SUBMITTING,
    EMAIL_SENT,
    RECEIPT_AUTH,
    RECEIPT_CANCELLED,
    RECEIPT_ISSUED,
    RECEIPT_PENDING,
    RECEIPT_RECONCILE,
    RECEIPT_SUBMITTING,
)
from app.domain.payments.entities import PaymentAttempt as PaymentAttemptRecord
from app.domain.payments.entities import Refund as RefundRecord
from app.domain.receipts.entities import NalogSession, NpdReceipt
from app.infrastructure.persistence.models import NalogSession as NalogSessionRow
from app.infrastructure.persistence.models import NpdReceipt as NpdReceiptRow
from app.infrastructure.persistence.models import Order, PaymentAttempt, User
from app.infrastructure.persistence.models import Refund as RefundRow
from app.infrastructure.persistence.transactions import SqlTransaction


class SqlRepository(SqlTransaction):
    def get(self, receipt_id: uuid.UUID, *, with_for_update: bool = False) -> NpdReceipt | None:
        statement = select(NpdReceiptRow).where(NpdReceiptRow.id == receipt_id)
        if with_for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def get_by_payment(self, payment_id: uuid.UUID) -> NpdReceipt | None:
        return self.session.scalar(
            select(NpdReceiptRow).where(NpdReceiptRow.payment_attempt_id == payment_id)
        )

    def add(self, record: NpdReceipt) -> NpdReceipt:
        return self._persist(record, NpdReceiptRow)

    def ensure_for_succeeded_payment(
        self,
        *,
        payment_id: uuid.UUID,
        order_id: uuid.UUID,
        amount_kopecks: int,
        service_name: str,
        operation_time: datetime,
        email: str | None,
    ) -> None:
        if self.get_by_payment(payment_id) is not None:
            return
        now = operation_time
        self.add(
            NpdReceipt(
                id=uuid.uuid4(),
                payment_attempt_id=payment_id,
                order_id=order_id,
                amount_kopecks=amount_kopecks,
                service_name=service_name,
                operation_time=operation_time,
                customer_email=email,
                receipt_status=RECEIPT_PENDING,
                email_status="pending",
                created_at=now,
                updated_at=now,
            )
        )
        self.flush()

    def due_ids(self, limit: int = 50) -> list[uuid.UUID]:
        statement = (
            select(NpdReceiptRow.id)
            .where(
                or_(
                    NpdReceiptRow.receipt_status.in_(
                        (
                            RECEIPT_PENDING,
                            RECEIPT_SUBMITTING,
                            RECEIPT_RECONCILE,
                            RECEIPT_AUTH,
                        )
                    ),
                    and_(
                        NpdReceiptRow.receipt_status == RECEIPT_ISSUED,
                        NpdReceiptRow.email_status != EMAIL_SENT,
                        NpdReceiptRow.cancel_status.is_distinct_from(CANCEL_DONE),
                    ),
                    and_(
                        NpdReceiptRow.cancel_status.in_(
                            (
                                CANCEL_PENDING,
                                CANCEL_SUBMITTING,
                                CANCEL_RECONCILE,
                                "auth_expired",
                                "error",
                            )
                        ),
                        NpdReceiptRow.receipt_status != RECEIPT_CANCELLED,
                    ),
                )
            )
            .limit(limit)
        )
        return list(self.session.scalars(statement).all())

    def succeeded_payments_without_receipt(
        self, limit: int = 100
    ) -> list[tuple[PaymentAttemptRecord, datetime | None, str | None]]:
        statement = (
            select(PaymentAttempt, Order.paid_at, User.email)
            .join(Order, Order.id == PaymentAttempt.order_id)
            .outerjoin(User, User.id == Order.user_id)
            .outerjoin(NpdReceiptRow, NpdReceiptRow.payment_attempt_id == PaymentAttempt.id)
            .where(PaymentAttempt.status == "succeeded", NpdReceiptRow.id.is_(None))
            .order_by(PaymentAttempt.created_at, PaymentAttempt.id)
            .limit(limit)
        )
        rows = self.session.execute(statement)
        return [(attempt, paid_at, email) for attempt, paid_at, email in rows]

    def succeeded_refunds_for_issued(
        self, limit: int = 100
    ) -> list[tuple[NpdReceipt, RefundRecord]]:
        statement = (
            select(NpdReceiptRow, RefundRow)
            .join(RefundRow, RefundRow.payment_attempt_id == NpdReceiptRow.payment_attempt_id)
            .where(
                RefundRow.status == "succeeded",
                NpdReceiptRow.receipt_status.in_(ACTIVE_RECEIPT),
                NpdReceiptRow.receipt_status != RECEIPT_CANCELLED,
            )
            .limit(limit)
        )
        return [(receipt, refund) for receipt, refund in self.session.execute(statement).all()]

    def get_session(self, key: str = "default") -> NalogSession | None:
        return self.session.get(NalogSessionRow, key)

    def save_session(self, record: NalogSession) -> NalogSession:
        current = self.get_session(record.key)
        if current is None:
            return self._persist(record, NalogSessionRow)
        current.inn = record.inn
        current.token_expire_in = record.token_expire_in
        current.payload = record.payload
        current.status = record.status
        current.updated_at = record.updated_at
        return current
