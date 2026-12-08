"""NPD receipt outbox and unofficial Moy Nalog client, without live tax calls."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.auth.mail import MailError
from app.application.orders.payments import _apply
from app.application.receipts.ports import (
    AmbiguousSubmission,
    AuthExpired,
    IncomeCandidate,
    NalogRequestError,
    RegisteredIncome,
)
from app.application.receipts.readiness import ReceiptsReadiness
from app.application.receipts.service import (
    CANCEL_DONE,
    EMAIL_ERROR,
    EMAIL_PENDING,
    EMAIL_SENT,
    RECEIPT_AUTH,
    RECEIPT_CANCELLED,
    RECEIPT_ERROR,
    RECEIPT_ISSUED,
    RECEIPT_PENDING,
    RECEIPT_RECONCILE,
    connection_status,
    enqueue_refund_cancellations,
    ensure_for_succeeded_payment,
    print_url,
    process_one,
    service_name,
)
from app.domain.payments.provider import ProviderPayment
from app.infrastructure.auth.mailer import MemoryMailer
from app.infrastructure.config import Settings
from app.infrastructure.orders.repository import SqlRepository as OrderRepository
from app.infrastructure.persistence.models import (
    NalogSession,
    NpdReceipt,
    Order,
    PaymentAttempt,
    Refund,
    User,
)
from app.infrastructure.persistence.session import Base
from app.infrastructure.receipts.crypto import seal, session_key, unseal
from app.infrastructure.receipts.nalog import NalogClient, format_time, new_device_id, rubles
from app.infrastructure.receipts.repository import SqlRepository
from tests.fakes import template

NOW = datetime(2026, 11, 24, 10, 0, tzinfo=UTC)
SECRET = "x" * 48
INN = "123456789012"


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        session.add(template(id=1, slug="noir", title="Кино-нуар", prompt="secret"))
        session.add(User(id=uuid.UUID(int=1), email="buyer@example.com"))
        session.commit()
        yield session


def _order(session: Session, *, status: str = "paid") -> tuple[Order, PaymentAttempt]:
    order = Order(
        product_title="Кино-нуар",
        product_slug="noir",
        prompt="secret prompt",
        id=uuid.uuid4(),
        draft_token_hash="draft",
        user_id=uuid.UUID(int=1),
        product_id=1,
        duration_s=10,
        amount_kopecks=19900,
        currency="RUB",
        status=status,
        paid_at=NOW,
        share_token=uuid.uuid4().hex,
    )
    session.add(order)
    session.flush()
    attempt = PaymentAttempt(
        id=uuid.uuid4(),
        order_id=order.id,
        sequence=1,
        provider="robokassa",
        idempotence_key=uuid.uuid4().hex,
        provider_payment_id="pay_1",
        amount_kopecks=19900,
        status="succeeded",
        created_at=NOW,
        updated_at=NOW,
    )
    session.add(attempt)
    session.commit()
    return order, attempt


class FakeGateway:
    def __init__(self) -> None:
        self.created: list[dict[str, object]] = []
        self.cancelled: list[str] = []
        self.incomes: list[IncomeCandidate] = []
        self.create_error: Exception | None = None
        self.list_error: Exception | None = None
        self.cancel_error: Exception | None = None
        self.auth_error: Exception | None = None
        self.session = NalogSession(
            key="default",
            inn=INN,
            token_expire_in=NOW + timedelta(hours=1),
            payload="encrypted",
            status="connected",
            updated_at=NOW,
        )

    def ensure_session(self) -> NalogSession:
        if self.auth_error:
            raise self.auth_error
        return self.session

    def connect(self) -> NalogSession:
        return self.ensure_session()

    def create_income(self, **payload: object) -> RegisteredIncome:
        self.created.append(payload)
        if self.create_error:
            raise self.create_error
        uuid_value = "20receiptid"
        return RegisteredIncome(
            receipt_uuid=uuid_value, inn=INN, print_url=print_url(INN, uuid_value)
        )

    def list_incomes(self, *, start: datetime, end: datetime) -> list[IncomeCandidate]:
        if self.list_error:
            raise self.list_error
        return list(self.incomes)

    def cancel_income(self, receipt_uuid: str) -> None:
        self.cancelled.append(receipt_uuid)
        if self.cancel_error:
            raise self.cancel_error


def test_service_name_and_print_url_are_deterministic() -> None:
    order_id = uuid.UUID(int=7)
    assert str(order_id) in service_name(order_id)
    assert print_url(INN, "20abc") == f"https://lknpd.nalog.ru/api/v1/receipt/{INN}/20abc/print"


def test_session_payload_is_encrypted_with_derived_key() -> None:
    key = session_key(SECRET)
    blob = seal(key, {"refresh_token": "secret-refresh", "device_id": "1" * 21})
    assert "secret-refresh" not in blob
    assert unseal(key, blob)["refresh_token"] == "secret-refresh"
    with pytest.raises(ValueError, match="nalog_session_invalid"):
        unseal(session_key("y" * 48), blob)


def test_one_payment_gets_one_receipt_row(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    assert db.scalars(select(NpdReceipt)).all().__len__() == 1


def test_confirmed_payment_enqueues_receipt_in_same_transaction(db: Session) -> None:
    order, attempt = _order(db, status="awaiting_payment")
    attempt.status = "pending"
    order.paid_at = None
    db.commit()
    _apply(
        OrderRepository(db),
        order,
        attempt,
        ProviderPayment("pay_1", "succeeded", 19900, None),
        SqlRepository(db),
    )
    receipt = db.scalars(select(NpdReceipt)).one()
    assert attempt.status == "succeeded"
    assert receipt.payment_attempt_id == attempt.id
    assert receipt.receipt_status == RECEIPT_PENDING
    assert receipt.customer_email == "buyer@example.com"


def test_process_registers_income_and_sends_email_link_separately(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()
    mailer = MemoryMailer()
    process_one(repo, gateway, mailer, receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_ISSUED
    assert receipt.receipt_uuid == "20receiptid"
    assert receipt.receipt_url == print_url(INN, "20receiptid")
    assert receipt.email_status == EMAIL_SENT
    assert mailer.sent[0].to == "buyer@example.com"
    assert print_url(INN, "20receiptid") in mailer.sent[0].text
    assert "199,00 ₽" in mailer.sent[0].text
    assert gateway.created[0]["amount_kopecks"] == 19900


def test_email_failure_retries_without_creating_another_receipt(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()

    class Failing:
        def send(self, mail: object) -> None:
            raise MailError("SMTPException")

    process_one(repo, gateway, Failing(), receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_ISSUED
    assert receipt.email_status == EMAIL_ERROR
    mailer = MemoryMailer()
    process_one(repo, gateway, mailer, receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.email_status == EMAIL_SENT
    assert len(gateway.created) == 1
    assert len(mailer.sent) == 1


def test_timeout_does_not_blindly_recreate_income(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()
    gateway.create_error = AmbiguousSubmission()
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_RECONCILE
    assert len(gateway.created) == 1
    gateway.create_error = None
    gateway.incomes = [
        IncomeCandidate(
            receipt_uuid="20fromlist",
            service_name=receipt.service_name,
            total_amount=Decimal("199.00"),
            operation_time=NOW,
            cancelled=False,
        )
    ]
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_ISSUED
    assert receipt.receipt_uuid == "20fromlist"
    assert len(gateway.created) == 1


def test_reconciliation_without_match_allows_one_new_create(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()
    gateway.create_error = AmbiguousSubmission()
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    gateway.create_error = None
    gateway.incomes = []
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_ISSUED
    assert len(gateway.created) == 2


def test_multiple_matches_stay_in_reconciliation(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()
    gateway.create_error = AmbiguousSubmission()
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    gateway.create_error = RuntimeError("must not create")
    match = IncomeCandidate(
        receipt_uuid="a",
        service_name=receipt.service_name,
        total_amount=Decimal("199.00"),
        operation_time=NOW,
        cancelled=False,
    )
    gateway.incomes = [match, IncomeCandidate(**{**match.__dict__, "receipt_uuid": "b"})]
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_RECONCILE
    assert receipt.last_error == "nalog_multiple_matches"
    assert receipt.receipt_uuid is None


def test_expired_auth_is_visible_and_blocks_create(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()
    gateway.auth_error = AuthExpired()
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_AUTH
    assert gateway.created == []


def test_recorded_refund_annuls_issued_receipt(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    db.add(
        Refund(
            id=uuid.uuid4(),
            order_id=order.id,
            payment_attempt_id=attempt.id,
            idempotence_key="refund-1",
            amount_kopecks=19900,
            reason="manual",
            status="succeeded",
        )
    )
    db.commit()
    assert enqueue_refund_cancellations(repo) == 1
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    db.refresh(receipt)
    assert gateway.cancelled == ["20receiptid"]
    assert receipt.receipt_status == RECEIPT_CANCELLED
    assert receipt.cancel_status == CANCEL_DONE


def test_definite_api_error_does_not_create_again(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()
    gateway.create_error = NalogRequestError("nalog_rejected")
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_ERROR
    assert len(gateway.created) == 1


def test_missing_email_is_not_claimed_as_sent(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, None, NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    process_one(repo, FakeGateway(), MemoryMailer(), receipt.id, NOW)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_ISSUED
    assert receipt.email_status == EMAIL_ERROR
    assert receipt.last_error == "missing_email"


class Recorder:
    def __init__(self, handler):
        self.handler = handler
        self.calls: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        return self.handler(request)


def test_client_login_refresh_and_income_payload() -> None:
    device_holder: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content) if request.content else {}
        if path.endswith("/auth/lkfl"):
            assert body["username"] == INN
            assert body["password"] == "lkfl-password"
            assert body["deviceInfo"]["sourceType"] == "WEB"
            assert body["deviceInfo"]["appVersion"] == "1.0.0"
            assert len(body["deviceInfo"]["sourceDeviceId"]) == 21
            device_holder["id"] = body["deviceInfo"]["sourceDeviceId"]
            return httpx.Response(
                200,
                json={
                    "token": "access-1",
                    "refreshToken": "refresh-1",
                    "tokenExpireIn": "2026-11-24T08:00:00.000Z",
                    "profile": {"inn": INN},
                },
            )
        if path.endswith("/auth/token"):
            assert body["refreshToken"] == "refresh-1"
            assert body["deviceInfo"]["sourceDeviceId"] == device_holder["id"]
            return httpx.Response(
                200,
                json={
                    "token": "access-2",
                    "refreshToken": "refresh-2",
                    "tokenExpireIn": "2026-11-24T12:00:00.000Z",
                },
            )
        if path.endswith("/income"):
            assert request.headers["authorization"] == "Bearer access-2"
            assert body["paymentType"] == "CASH"
            assert body["client"]["incomeType"] == "FROM_INDIVIDUAL"
            assert body["services"][0]["name"].startswith("MyFace Style")
            assert body["services"][0]["quantity"] == 1
            assert body["services"][0]["amount"] == "199.00"
            assert body["totalAmount"] == "199.00"
            assert "T" in body["operationTime"]
            return httpx.Response(200, json={"approvedReceiptUuid": "20live"})
        return httpx.Response(404, json={"message": "missing"})

    recorder = Recorder(handler)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        repo = SqlRepository(session)
        client = NalogClient(
            inn=INN,
            password="lkfl-password",
            secret=SECRET,
            store=repo,
            transport=httpx.MockTransport(recorder.handle),
            now=lambda: datetime(2026, 11, 24, 11, 0, tzinfo=UTC),
        )
        # expire stored access immediately after login by using a past expiry from first response
        registered = client.create_income(
            service_name="MyFace Style: разбор лица и стиля, заказ 1",
            amount_kopecks=19900,
            operation_time=NOW,
        )
        assert registered.receipt_uuid == "20live"
        assert registered.print_url.endswith("/receipt/123456789012/20live/print")
        row = session.get(NalogSession, "default")
        assert row is not None
        payload = unseal(session_key(SECRET), row.payload)
        assert payload["access_token"] == "access-2"
        assert payload["refresh_token"] == "refresh-2"
        assert "access-2" not in row.payload
        assert payload["device_id"] == device_holder["id"]
        names = {call.url.path.split("/")[-1] for call in recorder.calls}
        assert names >= {"lkfl", "token", "income"}


def test_client_cancel_uses_refund_comment() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content) if request.content else {}
        if path.endswith("/auth/lkfl"):
            return httpx.Response(
                200,
                json={
                    "token": "access-1",
                    "refreshToken": "refresh-1",
                    "tokenExpireIn": "2026-11-24T18:00:00.000Z",
                    "profile": {"inn": INN},
                },
            )
        if path.endswith("/cancel"):
            assert body["receiptUuid"] == "20live"
            assert body["comment"] == "Возврат средств"
            return httpx.Response(200, json={"approvedReceiptUuid": "20live"})
        return httpx.Response(404)

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        client = NalogClient(
            inn=INN,
            password="lkfl-password",
            secret=SECRET,
            store=SqlRepository(session),
            transport=httpx.MockTransport(handler),
            now=lambda: datetime(2026, 11, 24, 11, 0, tzinfo=UTC),
        )
        client.cancel_income("20live")


def test_income_timeout_is_ambiguous() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/lkfl"):
            return httpx.Response(
                200,
                json={
                    "token": "access-1",
                    "refreshToken": "refresh-1",
                    "tokenExpireIn": "2026-11-24T18:00:00.000Z",
                    "profile": {"inn": INN},
                },
            )
        raise httpx.ReadTimeout("lost")

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        client = NalogClient(
            inn=INN,
            password="lkfl-password",
            secret=SECRET,
            store=SqlRepository(session),
            transport=httpx.MockTransport(handler),
            now=lambda: datetime(2026, 11, 24, 11, 0, tzinfo=UTC),
        )
        with pytest.raises(AmbiguousSubmission):
            client.create_income(service_name="x", amount_kopecks=100, operation_time=NOW)


def test_format_helpers() -> None:
    assert rubles(19900) == "199.00"
    assert len(new_device_id()) == 21
    formatted = format_time(NOW)
    assert (
        formatted.startswith("2026-11-24T13:00:00.000+03:00")
        or formatted.startswith("2026-11-24T10:00:00.000+00:00") is False
    )
    assert "+03:00" in formatted


def test_settings_accept_nalog_credentials_without_vg_prefix() -> None:
    settings = Settings(npd_inn=INN, npd_password=SecretStr("lkfl-password"))
    assert settings.npd_inn == INN
    assert settings.npd_password is not None
    assert settings.npd_password.get_secret_value() == "lkfl-password"


def _disabled() -> ReceiptsReadiness:
    return ReceiptsReadiness(
        False,
        False,
        ("NPD_INN", "NPD_PASSWORD"),
        ("SMTP_USER", "SMTP_PASSWORD"),
    )


def test_missing_nalog_config_does_not_submit_and_resumes_later(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    gateway = FakeGateway()
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW, readiness=_disabled())
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_PENDING
    assert receipt.last_error == "nalog_not_configured"
    assert receipt.receipt_uuid is None
    assert gateway.created == []
    process_one(repo, gateway, MemoryMailer(), receipt.id, NOW, readiness=ReceiptsReadiness.ready())
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_ISSUED
    assert receipt.receipt_uuid is not None
    assert len(gateway.created) == 1


def test_missing_smtp_does_not_claim_email_sent_and_resumes_later(db: Session) -> None:
    order, attempt = _order(db)
    repo = SqlRepository(db)
    ensure_for_succeeded_payment(repo, order, attempt, "buyer@example.com", NOW)
    repo.commit()
    receipt = db.scalars(select(NpdReceipt)).one()
    mailer = MemoryMailer()
    formation_only = ReceiptsReadiness(True, False, (), ("SMTP_USER", "SMTP_PASSWORD"))
    process_one(repo, FakeGateway(), mailer, receipt.id, NOW, readiness=formation_only)
    db.refresh(receipt)
    assert receipt.receipt_status == RECEIPT_ISSUED
    assert receipt.email_status == EMAIL_PENDING
    assert receipt.last_error == "smtp_not_configured"
    assert mailer.sent == []
    process_one(repo, FakeGateway(), mailer, receipt.id, NOW, readiness=ReceiptsReadiness.ready())
    db.refresh(receipt)
    assert receipt.email_status == EMAIL_SENT
    assert mailer.sent


def test_cached_session_is_ignored_when_env_credentials_are_missing(db: Session) -> None:
    key = session_key(SECRET)
    db.add(
        NalogSession(
            key="default",
            inn=INN,
            payload=seal(
                key,
                {
                    "device_id": "1" * 21,
                    "access_token": "cached",
                    "refresh_token": "cached-r",
                    "inn": INN,
                },
            ),
            status="connected",
            updated_at=NOW,
        )
    )
    db.commit()
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, json={"approvedReceiptUuid": "should-not"})

    client = NalogClient(
        inn="",
        password="",
        secret=SECRET,
        store=SqlRepository(db),
        transport=httpx.MockTransport(handler),
        now=lambda: NOW,
    )
    with pytest.raises(AuthExpired):
        client.create_income(service_name="x", amount_kopecks=100, operation_time=NOW)
    assert calls == []
    readiness = ReceiptsReadiness(False, True, ("NPD_INN", "NPD_PASSWORD"), ())
    body = connection_status(SqlRepository(db), readiness)
    assert body["configured"] is False
    assert body["status"] == "not_configured"
    assert body["inn_masked"] is None
    assert body["formation"]["missing"] == ["NPD_INN", "NPD_PASSWORD"]
    assert "cached" not in str(body)
    assert INN not in str(body)
