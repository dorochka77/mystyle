import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.funnel import service
from app.infrastructure.auth.sessions import MemorySessionStore, get_admin_session_store
from app.infrastructure.config import get_settings
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import FunnelEvent
from app.infrastructure.persistence.session import Base
from main import create_app


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s


@pytest.fixture
def client(session: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(get_settings(), "admin_login", "admin")
    monkeypatch.setattr(get_settings(), "admin_password", SecretStr("s3cret-pass"))
    app = create_app()
    store = MemorySessionStore()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_admin_session_store] = lambda: store
    return TestClient(app)


def test_beacon_sets_cookie_and_counts_once_per_day(client: TestClient, session: Session) -> None:
    first = client.post("/api/funnel", json={"step": "site"})
    assert first.status_code == 204
    assert service.VISITOR_COOKIE in first.cookies
    again = client.post("/api/funnel", json={"step": "site"})
    assert again.status_code == 204
    assert session.scalar(select(func.count()).select_from(FunnelEvent)) == 1


def test_upload_page_and_missing_upload(client: TestClient) -> None:
    client.post("/api/funnel", json={"step": "site"})
    client.post("/api/funnel", json={"step": "upload_page"})
    login = client.post("/api/admin/login", json={"login": "admin", "password": "s3cret-pass"})
    assert login.status_code == 200
    data = client.get("/api/admin/funnel", params={"period": "all"}).json()
    assert data == {
        "site": 1,
        "upload_page": 1,
        "uploaded": 0,
        "not_uploaded": 1,
        "registered": 0,
        "paid_users": 0,
        "paid_users_period": 0,
        "paid_orders_period": 0,
        "unpaid_orders_period": 0,
        "revenue_kopecks": 0,
        "tax_kopecks": 0,
        "robokassa_fee_kopecks": 0,
        "routerai_cost_kopecks": 0,
        "preview_routerai_cost_kopecks": 0,
        "paid_routerai_cost_kopecks": 0,
        "net_kopecks": 0,
        "photo_rejected": 0,
        "photo_reject_reasons": {},
        "pay_step_opened": 0,
        "pay_button_clicked": 0,
        "order_created": 0,
        "payment_url_issued": 0,
        "pdf_downloaded": 0,
        "free_preview_started": 0,
        "free_preview_ready": 0,
        "free_preview_image_viewed": 0,
        "free_preview_limited": 0,
        "free_preview_to_pay": 0,
        "checkout_validation_errors": 0,
        "checkout_validation_error_reasons": {},
    }


def test_uploaded_is_not_counted_as_missing(client: TestClient, session: Session) -> None:
    client.post("/api/funnel", json={"step": "upload_page"})
    token = client.cookies[service.VISITOR_COOKIE]
    service.record(session, service.token_hash(token), service.PHOTO_UPLOADED)
    client.post("/api/admin/login", json={"login": "admin", "password": "s3cret-pass"})
    data = client.get("/api/admin/funnel").json()
    assert data["uploaded"] == 1
    assert data["not_uploaded"] == 0


def test_admin_funnel_requires_login(client: TestClient) -> None:
    assert client.get("/api/admin/funnel").status_code == 401


def test_bot_is_ignored(client: TestClient, session: Session) -> None:
    r = client.post(
        "/api/funnel",
        json={"step": "site"},
        headers={"user-agent": "Googlebot/2.1"},
    )
    assert r.status_code == 204
    assert session.scalar(select(func.count()).select_from(FunnelEvent)) == 0


def test_client_cannot_mark_upload(client: TestClient) -> None:
    r = client.post("/api/funnel", json={"step": "photo_uploaded"})
    assert r.status_code == 422


def test_period_excludes_old_visits(session: Session) -> None:
    old = datetime.now(UTC) - timedelta(days=10)
    service.record(session, "a" * 64, service.SITE, now=old)
    service.record(session, "b" * 64, service.SITE)
    today = service.stats(session, "today")
    week = service.stats(session, "week")
    assert today.site == 1
    assert week.site == 1
    assert service.stats(session, "all").site == 2


def test_registered_paid_and_revenue(client: TestClient, session: Session) -> None:
    from app.infrastructure.persistence.models import Order, PaymentAttempt, User

    buyer = uuid.uuid4()
    session.add(User(id=buyer, email="buyer@example.com"))
    order_id = uuid.uuid4()
    session.add(
        Order(
            id=order_id,
            draft_token_hash="draft",
            product_title="Разбор",
            product_slug="razbor",
            prompt="",
            duration_s=0,
            amount_kopecks=19900,
            user_id=buyer,
            status="paid",
        )
    )
    session.add(
        PaymentAttempt(
            order_id=order_id,
            provider="robokassa",
            idempotence_key="idem-funnel",
            amount_kopecks=19900,
            status="succeeded",
        )
    )
    session.commit()
    client.post("/api/admin/login", json={"login": "admin", "password": "s3cret-pass"})
    data = client.get("/api/admin/funnel").json()
    assert data["registered"] == 1
    assert data["paid_users"] == 1
    assert data["revenue_kopecks"] == 19900
    assert data["tax_kopecks"] == 796
    assert data["robokassa_fee_kopecks"] == 677
    assert data["net_kopecks"] == 18427


def test_funnel_pay_step_and_reject_reasons(client: TestClient, session: Session) -> None:
    from app.application.funnel import service as funnel_svc

    r1 = client.post("/api/funnel", json={"step": "pay_step_opened"})
    assert r1.status_code == 204
    r2 = client.post("/api/funnel", json={"step": "free_preview_to_pay"})
    assert r2.status_code == 204
    funnel_svc.record(session, "v-rej-1", funnel_svc.PHOTO_REJECTED, reason="no_face")
    funnel_svc.record(session, "v-rej-2", funnel_svc.PHOTO_REJECTED, reason="face_small")
    funnel_svc.record(session, "v-rej-3", funnel_svc.PHOTO_REJECTED, reason="no_face")

    login = client.post("/api/admin/login", json={"login": "admin", "password": "s3cret-pass"})
    assert login.status_code == 200
    data = client.get("/api/admin/funnel", params={"period": "all"}).json()
    assert data["pay_step_opened"] == 1
    assert data["free_preview_to_pay"] == 1
    assert data["photo_rejected"] == 3
    assert data["photo_reject_reasons"] == {"no_face": 2, "face_small": 1}


def test_profit_since_hides_old_money_but_keeps_users(session: Session) -> None:
    from app.infrastructure.persistence.models import Order, PaymentAttempt, User
    from app.infrastructure.reporting.sqlalchemy import SqlReportingRepository

    buyer = uuid.uuid4()
    session.add(User(id=buyer, email="old@example.com"))
    order_id = uuid.uuid4()
    session.add(
        Order(
            id=order_id,
            draft_token_hash="draft-old",
            product_title="Разбор",
            product_slug="razbor",
            prompt="",
            duration_s=0,
            amount_kopecks=19900,
            user_id=buyer,
            status="paid",
        )
    )
    session.add(
        PaymentAttempt(
            order_id=order_id,
            provider="robokassa",
            idempotence_key="idem-old",
            amount_kopecks=19900,
            status="succeeded",
        )
    )
    session.commit()
    cut = datetime.now(UTC) + timedelta(minutes=1)
    data = service.stats(session, "all", profit_since=cut)
    assert data.revenue_kopecks == 0
    assert data.net_kopecks == 0
    assert data.paid_users == 1
    summary = SqlReportingRepository(session).summary(None, cut)
    assert summary.revenue_kopecks == 0
    assert summary.payments_succeeded == 0
    assert summary.users == 1
    assert service.stats(session, "all").revenue_kopecks == 19900


def test_upload_page_alerts_owner_once_per_visitor(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[tuple[str, str | None]] = []

    def fake(text: str, *, dedupe: str | None = None) -> None:
        sent.append((text, dedupe))

    monkeypatch.setattr("app.api.funnel.routes.safe_alert", fake)
    client.post("/api/funnel", json={"step": "site"})
    assert sent == []
    client.post("/api/funnel", json={"step": "upload_page"})
    client.post("/api/funnel", json={"step": "upload_page"})
    assert [text for text, _ in sent] == ["👀 Открыл загрузку фото", "👀 Открыл загрузку фото"]
    assert sent[0][1] == sent[1][1]
    assert sent[0][1] is not None
    assert sent[0][1].startswith("upload_page:")


def test_bot_upload_page_does_not_alert(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []
    monkeypatch.setattr(
        "app.api.funnel.routes.safe_alert",
        lambda text, *, dedupe=None: sent.append(text),
    )
    client.post(
        "/api/funnel",
        json={"step": "upload_page"},
        headers={"user-agent": "Googlebot/2.1"},
    )
    assert sent == []


def test_payment_funnel_steps_and_period_metrics(client: TestClient, session: Session) -> None:
    from app.infrastructure.persistence.models import Order, PaymentAttempt, User

    now = datetime.now(UTC)
    old = now - timedelta(days=45)

    # Посетитель загрузил фото 45 дней назад, а сегодня открыл страницу загрузки и НЕ загрузил фото.
    v1 = service.token_hash("visitor-token-long-enough-1")
    service.record(session, v1, service.PHOTO_UPLOADED, now=old)
    service.record(session, v1, service.UPLOAD_PAGE, now=now)

    # Новые шаги воронки оплаты.
    r = client.post("/api/funnel", json={"step": "pay_button_clicked"})
    assert r.status_code == 204
    token = client.cookies[service.VISITOR_COOKIE]
    service.record_from_cookie(session, token, service.ORDER_CREATED)
    service.record_from_cookie(session, token, service.PAYMENT_URL_ISSUED)
    service.record_from_cookie(session, token, service.PDF_DOWNLOADED)

    # Пользователь зарегистрировался 45 дней назад, а оплатил сегодня (проверяем когорту vs период).
    u_old = User(id=uuid.uuid4(), email="old@example.com", created_at=old)
    o = Order(
        id=uuid.uuid4(),
        draft_token_hash="draft-funnel-1",
        user_id=u_old.id,
        product_id="razbor",
        product_title="Разбор",
        product_slug="razbor",
        duration_s=10,
        prompt="",
        amount_kopecks=20000,
        status="paid",
        source="site",
        created_at=now,
    )
    pa = PaymentAttempt(
        id=uuid.uuid4(),
        order_id=o.id,
        provider="robokassa",
        idempotence_key="idem-period-test",
        amount_kopecks=20000,
        status="succeeded",
        created_at=now,
    )
    session.add_all([u_old, o, pa])
    session.commit()

    today = service.stats(session, "today", now=now)
    assert today.upload_page == 1
    assert today.uploaded == 0
    assert today.not_uploaded == 1
    assert today.pay_button_clicked == 1
    assert today.order_created == 1
    assert today.payment_url_issued == 1
    assert today.pdf_downloaded == 1
    # Когорта новых за сегодня = 0, но оплативших за период = 1.
    assert today.registered == 0
    assert today.paid_users == 0
    assert today.paid_users_period == 1


def test_p0_funnel_events_and_whitelist_sanitization(client: TestClient, session: Session) -> None:
    # free_preview_image_viewed and checkout_validation_error are accepted via /api/funnel
    assert client.post("/api/funnel", json={"step": "free_preview_image_viewed"}).status_code == 204
    assert (
        client.post(
            "/api/funnel",
            json={"step": "checkout_validation_error", "reason": "email_invalid"},
        ).status_code
        == 204
    )

    # Non-whitelisted PII reason must be stripped to None (never stored in DB)
    v_pii = service.token_hash("visitor-with-pii-attempt-0001")
    service.record(
        session,
        v_pii,
        service.CHECKOUT_VALIDATION_ERROR,
        reason="secret.user@example.com",
    )
    stored = session.scalar(
        select(FunnelEvent).where(
            FunnelEvent.visitor_hash == v_pii,
            FunnelEvent.step == service.CHECKOUT_VALIDATION_ERROR,
        )
    )
    assert stored is not None
    assert stored.reason is None

    # Another whitelisted reason
    v_priv = service.token_hash("visitor-privacy-missing-0002")
    service.record(session, v_priv, service.CHECKOUT_VALIDATION_ERROR, reason="privacy_missing")

    data = service.stats(session, "all")
    assert data.free_preview_image_viewed == 1
    assert data.checkout_validation_errors == 3
    assert data.checkout_validation_error_reasons == {
        "email_invalid": 1,
        "privacy_missing": 1,
    }


def test_p0_orders_split_and_failed_preview_routerai_cost(session: Session) -> None:
    from app.infrastructure.persistence.models import (
        FreePreview,
        Order,
        OrderReport,
        PaymentAttempt,
        User,
    )

    now = datetime.now(UTC)
    u = User(id=uuid.uuid4(), email="buyer@example.com", created_at=now)
    o_paid = Order(
        id=uuid.uuid4(),
        draft_token_hash="draft-paid",
        user_id=u.id,
        product_id=None,
        product_title="Разбор",
        product_slug="razbor",
        duration_s=10,
        prompt="",
        amount_kopecks=20000,
        status="fulfilled",
        source="site",
        created_at=now,
    )
    pa_ok = PaymentAttempt(
        id=uuid.uuid4(),
        order_id=o_paid.id,
        provider="robokassa",
        idempotence_key="idem-ok-1",
        amount_kopecks=20000,
        status="succeeded",
        created_at=now,
    )
    o_unpaid = Order(
        id=uuid.uuid4(),
        draft_token_hash="draft-unpaid",
        user_id=u.id,
        product_id=None,
        product_title="Разбор",
        product_slug="razbor",
        duration_s=10,
        prompt="",
        amount_kopecks=20000,
        status="awaiting_payment",
        source="site",
        created_at=now,
    )
    o_free = Order(
        id=uuid.uuid4(),
        draft_token_hash="draft-free",
        user_id=u.id,
        product_id=None,
        product_title="Разбор",
        product_slug="razbor",
        duration_s=10,
        prompt="",
        amount_kopecks=0,
        status="fulfilled",
        source="site",
        created_at=now,
    )
    rep = OrderReport(
        id=uuid.uuid4(),
        order_id=o_paid.id,
        status="succeeded",
        cost_kopecks=2400,
        created_at=now,
    )
    fp_ok = FreePreview(
        id=uuid.uuid4(),
        photo_id=uuid.uuid4(),
        draft_token_hash="draft-ok",
        visitor_hash="vh-ok",
        device_hash="dh-ok",
        ip_hash="iph-ok",
        day=service.moscow_day(now),
        status="succeeded",
        cost_kopecks=400,
        created_at=now,
    )
    fp_failed_cost = FreePreview(
        id=uuid.uuid4(),
        photo_id=uuid.uuid4(),
        draft_token_hash="draft-fail",
        visitor_hash="vh-fail-cost",
        device_hash="dh-fail",
        ip_hash="iph-fail",
        day=service.moscow_day(now),
        status="failed",
        cost_kopecks=70,
        created_at=now,
    )
    fp_limited = FreePreview(
        id=uuid.uuid4(),
        photo_id=uuid.uuid4(),
        draft_token_hash="draft-lim",
        visitor_hash="vh-lim",
        device_hash="dh-lim",
        ip_hash="iph-lim",
        day=service.moscow_day(now),
        status="limited",
        cost_kopecks=0,
        created_at=now,
    )
    session.add_all([u, o_paid, pa_ok, o_unpaid, o_free, rep, fp_ok, fp_failed_cost, fp_limited])
    session.commit()

    data = service.stats(session, "today", now=now)
    assert data.paid_orders_period == 1
    assert data.unpaid_orders_period == 1
    assert data.paid_routerai_cost_kopecks == 2400
    assert data.preview_routerai_cost_kopecks == 470
    assert data.routerai_cost_kopecks == 2870
