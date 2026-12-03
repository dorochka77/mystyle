"""Receipt outbox, tax-session store and unofficial Moy Nalog gateway ports."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from app.domain.payments.entities import PaymentAttempt, Refund
from app.domain.receipts.entities import NalogSession, NpdReceipt


@dataclass(frozen=True)
class IncomeCandidate:
    receipt_uuid: str
    service_name: str
    total_amount: Decimal
    operation_time: datetime | None
    cancelled: bool


@dataclass(frozen=True)
class RegisteredIncome:
    receipt_uuid: str
    inn: str
    print_url: str


class AuthExpired(Exception):
    """Refresh failed and password login is missing or rejected."""


class AmbiguousSubmission(Exception):
    """The request may have been accepted, but the result is unknown."""


class NalogRequestError(Exception):
    """A definite API rejection that must not be retried as a new income."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class ReceiptsOutbox(Protocol):
    def ensure_for_succeeded_payment(
        self,
        *,
        payment_id: uuid.UUID,
        order_id: uuid.UUID,
        amount_kopecks: int,
        service_name: str,
        operation_time: datetime,
        email: str | None,
    ) -> None: ...


class Repository(ReceiptsOutbox, Protocol):
    def get(self, receipt_id: uuid.UUID, *, with_for_update: bool = False) -> NpdReceipt | None: ...
    def get_by_payment(self, payment_id: uuid.UUID) -> NpdReceipt | None: ...
    def add(self, record: NpdReceipt) -> NpdReceipt: ...
    def due_ids(self, limit: int = 50) -> list[uuid.UUID]: ...
    def succeeded_payments_without_receipt(
        self, limit: int = 100
    ) -> list[tuple[PaymentAttempt, datetime | None, str | None]]: ...
    def succeeded_refunds_for_issued(self, limit: int = 100) -> list[tuple[NpdReceipt, Refund]]: ...
    def get_session(self, key: str = "default") -> NalogSession | None: ...
    def save_session(self, record: NalogSession) -> NalogSession: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
    def flush(self) -> None: ...


class NalogGateway(Protocol):
    def ensure_session(self) -> NalogSession: ...
    def connect(self) -> NalogSession: ...
    def create_income(
        self,
        *,
        service_name: str,
        amount_kopecks: int,
        operation_time: datetime,
    ) -> RegisteredIncome: ...
    def list_incomes(self, *, start: datetime, end: datetime) -> list[IncomeCandidate]: ...
    def cancel_income(self, receipt_uuid: str) -> None: ...
