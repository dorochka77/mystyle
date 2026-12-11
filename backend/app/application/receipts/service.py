"""NPD receipt outbox: one payment, one income; email is a separate delivery job."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.application.auth.mail import Mailer, MailError
from app.application.receipts.mail import receipt_mail
from app.application.receipts.ports import (
    AmbiguousSubmission,
    AuthExpired,
    NalogGateway,
    NalogRequestError,
    ReceiptsOutbox,
    RegisteredIncome,
    Repository,
)
from app.application.receipts.readiness import ReceiptsReadiness
from app.domain.orders.entities import Order
from app.domain.payments.entities import PaymentAttempt
from app.domain.razbor.entities import colors_marker
from app.domain.receipts.entities import NpdReceipt

RECEIPT_PENDING = "pending"
RECEIPT_SUBMITTING = "submitting"
RECEIPT_ISSUED = "issued"
RECEIPT_RECONCILE = "needs_reconciliation"
RECEIPT_ERROR = "error"
RECEIPT_AUTH = "auth_expired"
RECEIPT_CANCELLED = "cancelled"

EMAIL_PENDING = "pending"
EMAIL_SENT = "sent"
EMAIL_ERROR = "error"

CANCEL_PENDING = "pending"
CANCEL_SUBMITTING = "submitting"
CANCEL_RECONCILE = "needs_reconciliation"
CANCEL_DONE = "cancelled"
CANCEL_ERROR = "error"
CANCEL_AUTH = "auth_expired"

ACTIVE_RECEIPT = (
    RECEIPT_PENDING,
    RECEIPT_SUBMITTING,
    RECEIPT_ISSUED,
    RECEIPT_RECONCILE,
    RECEIPT_ERROR,
    RECEIPT_AUTH,
)
SESSION_KEY = "default"


def service_name(order_id: uuid.UUID, colors: bool = False) -> str:
    if colors:
        return f"MyFace Style: образ в других цветах, заказ {order_id}"
    return f"MyFace Style: разбор лица и стиля, заказ {order_id}"


def print_url(inn: str, receipt_uuid: str) -> str:
    return f"https://lknpd.nalog.ru/api/v1/receipt/{inn}/{receipt_uuid}/print"


def ensure_for_succeeded_payment(
    receipts: ReceiptsOutbox,
    order: Order,
    attempt: PaymentAttempt,
    email: str | None,
    now: datetime | None = None,
) -> None:
    if attempt.status != "succeeded":
        return
    receipts.ensure_for_succeeded_payment(
        payment_id=attempt.id,
        order_id=order.id,
        amount_kopecks=attempt.amount_kopecks,
        service_name=service_name(order.id, colors_marker(order.recipe_snapshot) is not None),
        operation_time=order.paid_at or now or datetime.now(UTC),
        email=email,
    )


def enqueue_missing(session: Repository, now: datetime | None = None) -> int:
    """Create missing outbox rows for already confirmed payments."""
    created = 0
    moment = now or datetime.now(UTC)
    for attempt, paid_at, email in session.succeeded_payments_without_receipt():
        session.ensure_for_succeeded_payment(
            payment_id=attempt.id,
            order_id=attempt.order_id,
            amount_kopecks=attempt.amount_kopecks,
            service_name=service_name(attempt.order_id),
            operation_time=paid_at or moment,
            email=email,
        )
        created += 1
    if created:
        session.commit()
    return created


def enqueue_refund_cancellations(session: Repository) -> int:
    """Annul an issued receipt only after a recorded successful refund."""
    queued = 0
    for receipt, _refund in session.succeeded_refunds_for_issued():
        if receipt.receipt_status != RECEIPT_ISSUED or receipt.receipt_uuid is None:
            continue
        if receipt.cancel_status in (
            CANCEL_SUBMITTING,
            CANCEL_RECONCILE,
            CANCEL_DONE,
            CANCEL_PENDING,
        ):
            continue
        receipt.cancel_status = CANCEL_PENDING
        receipt.last_error = None
        queued += 1
    if queued:
        session.commit()
    return queued


def process_one(
    session: Repository,
    gateway: NalogGateway,
    mailer: Mailer,
    receipt_id: uuid.UUID,
    now: datetime | None = None,
    readiness: ReceiptsReadiness | None = None,
) -> bool:
    receipt = session.get(receipt_id, with_for_update=True)
    if receipt is None:
        return False
    moment = now or datetime.now(UTC)
    state = readiness or ReceiptsReadiness.ready()
    try:
        if receipt.cancel_status in (
            CANCEL_PENDING,
            CANCEL_SUBMITTING,
            CANCEL_RECONCILE,
            CANCEL_AUTH,
            CANCEL_ERROR,
        ):
            if not state.formation_ready:
                receipt.last_error = "nalog_not_configured"
                session.commit()
            else:
                _cancel(session, gateway, receipt, moment)
        elif receipt.receipt_status != RECEIPT_ISSUED:
            if not state.formation_ready:
                receipt.last_error = "nalog_not_configured"
                session.commit()
            else:
                _register(session, gateway, receipt, moment)
        if receipt.receipt_status == RECEIPT_ISSUED and receipt.cancel_status != CANCEL_DONE:
            _deliver(session, mailer, receipt, moment, state)
    except Exception:
        session.rollback()
        raise
    return True


def _register(
    session: Repository, gateway: NalogGateway, receipt: NpdReceipt, now: datetime
) -> None:
    if receipt.receipt_status in (RECEIPT_ISSUED, RECEIPT_ERROR):
        return
    needs_check = receipt.receipt_status in (RECEIPT_SUBMITTING, RECEIPT_RECONCILE)
    if (needs_check or receipt.submitted_at is not None) and _reconcile(session, gateway, receipt):
        return
        # Reconciliation found no matching income: the previous POST likely did not register.
    try:
        gateway.ensure_session()
    except AuthExpired:
        receipt.receipt_status = RECEIPT_AUTH
        receipt.last_error = "nalog_auth_expired"
        session.commit()
        return
    receipt.receipt_status = RECEIPT_SUBMITTING
    receipt.submitted_at = receipt.submitted_at or now
    receipt.last_error = None
    session.commit()
    try:
        registered = gateway.create_income(
            service_name=receipt.service_name,
            amount_kopecks=receipt.amount_kopecks,
            operation_time=receipt.operation_time,
        )
    except AuthExpired:
        receipt.receipt_status = RECEIPT_AUTH
        receipt.last_error = "nalog_auth_expired"
        session.commit()
        return
    except AmbiguousSubmission:
        receipt.receipt_status = RECEIPT_RECONCILE
        receipt.last_error = "nalog_submission_unknown"
        session.commit()
        return
    except NalogRequestError as error:
        receipt.receipt_status = RECEIPT_ERROR
        receipt.last_error = error.code
        session.commit()
        return
    _apply_registration(receipt, registered)
    session.commit()


def _reconcile(session: Repository, gateway: NalogGateway, receipt: NpdReceipt) -> bool:
    try:
        gateway.ensure_session()
        start = receipt.operation_time - timedelta(days=1)
        end = (receipt.submitted_at or receipt.operation_time) + timedelta(days=1)
        found = [
            item
            for item in gateway.list_incomes(start=start, end=end)
            if not item.cancelled
            and item.service_name == receipt.service_name
            and item.total_amount == _rubles(receipt.amount_kopecks)
        ]
    except AuthExpired:
        receipt.receipt_status = RECEIPT_AUTH
        receipt.last_error = "nalog_auth_expired"
        session.commit()
        return True
    except AmbiguousSubmission:
        receipt.receipt_status = RECEIPT_RECONCILE
        receipt.last_error = "nalog_reconciliation_unavailable"
        session.commit()
        return True
    except NalogRequestError as error:
        receipt.receipt_status = RECEIPT_RECONCILE
        receipt.last_error = error.code
        session.commit()
        return True
    if len(found) > 1:
        receipt.receipt_status = RECEIPT_RECONCILE
        receipt.last_error = "nalog_multiple_matches"
        session.commit()
        return True
    if len(found) == 1:
        session_row = gateway.ensure_session()
        inn = session_row.inn or ""
        _apply_registration(
            receipt,
            RegisteredIncome(
                receipt_uuid=found[0].receipt_uuid,
                inn=inn,
                print_url=print_url(inn, found[0].receipt_uuid) if inn else "",
            ),
        )
        session.commit()
        return True
    return False


def _apply_registration(receipt: NpdReceipt, registered: RegisteredIncome) -> None:
    receipt.receipt_uuid = registered.receipt_uuid
    receipt.inn = registered.inn
    receipt.receipt_url = registered.print_url or print_url(registered.inn, registered.receipt_uuid)
    receipt.receipt_status = RECEIPT_ISSUED
    receipt.last_error = None
    if not receipt.customer_email:
        receipt.email_status = EMAIL_ERROR
        receipt.last_error = "missing_email"


def _deliver(
    session: Repository,
    mailer: Mailer,
    receipt: NpdReceipt,
    now: datetime,
    readiness: ReceiptsReadiness,
) -> None:
    if receipt.email_status == EMAIL_SENT or not receipt.receipt_url:
        return
    if not readiness.delivery_ready:
        receipt.last_error = "smtp_not_configured"
        session.commit()
        return
    if not receipt.customer_email:
        receipt.email_status = EMAIL_ERROR
        if receipt.last_error is None:
            receipt.last_error = "missing_email"
        session.commit()
        return
    try:
        mailer.send(
            receipt_mail(
                to=receipt.customer_email,
                service_name=receipt.service_name,
                amount_kopecks=receipt.amount_kopecks,
                receipt_url=receipt.receipt_url,
            )
        )
    except MailError:
        receipt.email_status = EMAIL_ERROR
        receipt.last_error = "smtp_rejected"
        session.commit()
        return
    receipt.email_status = EMAIL_SENT
    receipt.email_sent_at = now
    if receipt.last_error in {"smtp_rejected", "missing_email", "smtp_not_configured"}:
        receipt.last_error = None
    session.commit()


def _cancel(session: Repository, gateway: NalogGateway, receipt: NpdReceipt, now: datetime) -> None:
    if receipt.receipt_status != RECEIPT_ISSUED or not receipt.receipt_uuid:
        return
    if receipt.cancel_status == CANCEL_DONE:
        return
    if receipt.cancel_status in (CANCEL_SUBMITTING, CANCEL_RECONCILE) and _cancel_reconciled(
        session, gateway, receipt, now
    ):
        return
    try:
        gateway.ensure_session()
    except AuthExpired:
        receipt.cancel_status = CANCEL_AUTH
        receipt.last_error = "nalog_auth_expired"
        session.commit()
        return
    receipt.cancel_status = CANCEL_SUBMITTING
    session.commit()
    try:
        gateway.cancel_income(receipt.receipt_uuid)
    except AuthExpired:
        receipt.cancel_status = CANCEL_AUTH
        receipt.last_error = "nalog_auth_expired"
        session.commit()
        return
    except AmbiguousSubmission:
        receipt.cancel_status = CANCEL_RECONCILE
        receipt.last_error = "nalog_cancel_unknown"
        session.commit()
        return
    except NalogRequestError as error:
        receipt.cancel_status = CANCEL_ERROR
        receipt.last_error = error.code
        session.commit()
        return
    _mark_cancelled(receipt, now)
    session.commit()


def _cancel_reconciled(
    session: Repository, gateway: NalogGateway, receipt: NpdReceipt, now: datetime
) -> bool:
    try:
        gateway.ensure_session()
        start = receipt.operation_time - timedelta(days=1)
        end = now + timedelta(days=1)
        found = [
            item
            for item in gateway.list_incomes(start=start, end=end)
            if item.receipt_uuid == receipt.receipt_uuid
        ]
    except AuthExpired:
        receipt.cancel_status = CANCEL_AUTH
        receipt.last_error = "nalog_auth_expired"
        session.commit()
        return True
    except (AmbiguousSubmission, NalogRequestError):
        receipt.cancel_status = CANCEL_RECONCILE
        receipt.last_error = "nalog_cancel_unknown"
        session.commit()
        return True
    if len(found) == 1 and found[0].cancelled:
        _mark_cancelled(receipt, now)
        session.commit()
        return True
    return False


def _mark_cancelled(receipt: NpdReceipt, now: datetime) -> None:
    receipt.cancel_status = CANCEL_DONE
    receipt.receipt_status = RECEIPT_CANCELLED
    receipt.cancelled_at = now
    receipt.last_error = None


def _rubles(kopecks: int) -> Decimal:
    return (Decimal(kopecks) / 100).quantize(Decimal("0.01"))


def mask_inn(inn: str | None) -> str | None:
    if not inn:
        return None
    if len(inn) <= 4:
        return "•" * len(inn)
    return "•" * (len(inn) - 4) + inn[-4:]


def connection_status(session: Repository, readiness: ReceiptsReadiness) -> dict[str, object]:
    row = session.get_session(SESSION_KEY)
    # Without current env credentials a cached session must not look "configured".
    if not readiness.formation_ready:
        status = "not_configured"
        inn_masked = None
        token_expire_in = None
    elif row is None:
        status = "disconnected"
        inn_masked = None
        token_expire_in = None
    else:
        status = row.status
        inn_masked = mask_inn(row.inn)
        token_expire_in = row.token_expire_in
    return {
        "configured": readiness.formation_ready,
        "status": status,
        "inn_masked": inn_masked,
        "token_expire_in": token_expire_in,
        "formation": {
            "ready": readiness.formation_ready,
            "missing": list(readiness.formation_missing),
        },
        "delivery": {
            "ready": readiness.delivery_ready,
            "missing": list(readiness.delivery_missing),
        },
    }


def reconnect(gateway: NalogGateway) -> None:
    gateway.connect()
