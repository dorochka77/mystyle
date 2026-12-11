import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth.deps import CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE
from app.api.deps import get_mailer, get_payment_provider
from app.application.auth.mail import Mail, MailError
from app.application.auth.service import VerifyError, request_code, verify_code
from app.domain.photos.drafts import DRAFT_COOKIE, token_hash
from app.infrastructure.auth.mailer import MemoryMailer
from app.infrastructure.auth.repository import SqlRepository as SqlAuthRepository
from app.infrastructure.auth.sessions import MemorySessionStore, get_session_store
from app.infrastructure.config import get_settings
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.models import (
    Consent,
    LoginChallenge,
    Order,
    Photo,
    User,
)
from app.infrastructure.persistence.session import Base
from main import create_app
from tests.fakes import FakeProvider, template

DRAFT = "d" * 40


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s


class Env:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.mailer = MemoryMailer()
        self.store = MemorySessionStore()
        app = create_app()
        app.dependency_overrides[get_session] = lambda: db
        app.dependency_overrides[get_mailer] = lambda: self.mailer
        app.dependency_overrides[get_session_store] = lambda: self.store
        app.dependency_overrides[get_payment_provider] = FakeProvider
        self.client = TestClient(app)

    def code(self) -> str:
        m = re.search(r"\d{6}", self.mailer.sent[-1].text)
        assert m
        return m.group(0)

    def login(self, email: str = "Me@Example.com ") -> None:
        assert (
            self.client.post(
                "/api/auth/request", json={"email": email, "privacy": True, "pd_consent": True}
            ).status_code
            == 200
        )
        r = self.client.post(
            "/api/auth/verify",
            json={"email": email, "code": self.code(), "privacy": True, "pd_consent": True},
        )
        assert r.status_code == 200, r.text


@pytest.fixture
def env(db: Session) -> Env:
    return Env(db)


def challenges(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(LoginChallenge)) or 0


def test_full_login_flow(env: Env) -> None:
    env.login()
    mail = env.mailer.sent[0]
    assert mail.to == "me@example.com"
    assert env.code() in mail.subject
    assert env.client.get("/api/auth/me").json() == {"email": "me@example.com"}
    cookies = env.client.cookies
    assert cookies.get(SESSION_COOKIE)
    assert cookies.get(CSRF_COOKIE)


def test_nothing_secret_in_db(env: Env) -> None:
    env.client.post(
        "/api/auth/request", json={"email": "me@example.com", "privacy": True, "pd_consent": True}
    )
    ch = env.db.scalars(select(LoginChallenge)).one()
    assert "me@example.com" not in ch.email_hash
    assert env.code() not in ch.code_hash


def test_same_answer_for_any_email(env: Env) -> None:
    env.login("known@example.com")
    a = env.client.post(
        "/api/auth/request",
        json={"email": "unknown@example.com", "privacy": True, "pd_consent": True},
    )
    b = env.client.post(
        "/api/auth/request",
        json={"email": "other@example.com", "privacy": True, "pd_consent": True},
    )
    assert a.status_code == b.status_code == 200
    assert a.json() == b.json() == {"resend_after_s": 60}


def test_bad_email_rejected(env: Env) -> None:
    for bad in ["", "no-at", "a@b", "a b@c.ru", "x" * 300 + "@a.ru"]:
        r = env.client.post(
            "/api/auth/request", json={"email": bad, "privacy": True, "pd_consent": True}
        )
        assert r.status_code == 422, bad
    assert env.mailer.sent == []


def test_resend_only_after_60s(db: Session) -> None:
    mailer = MemoryMailer()
    t0 = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
    assert (
        request_code(
            SqlAuthRepository(db),
            mailer,
            "me@example.com",
            t0,
            secret=get_settings().secret_key.get_secret_value().encode(),
        ).resend_after_s
        == 60
    )
    r = request_code(
        SqlAuthRepository(db),
        mailer,
        "me@example.com",
        t0 + timedelta(seconds=20),
        secret=get_settings().secret_key.get_secret_value().encode(),
    )
    assert 39 <= r.resend_after_s <= 41
    assert len(mailer.sent) == 1
    request_code(
        SqlAuthRepository(db),
        mailer,
        "me@example.com",
        t0 + timedelta(seconds=61),
        secret=get_settings().secret_key.get_secret_value().encode(),
    )
    assert len(mailer.sent) == 2


def test_new_code_kills_old_one(db: Session) -> None:
    mailer = MemoryMailer()
    t0 = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
    request_code(
        SqlAuthRepository(db),
        mailer,
        "me@example.com",
        t0,
        secret=get_settings().secret_key.get_secret_value().encode(),
    )
    old = re.findall(r"\d{6}", mailer.sent[0].text)[0]
    request_code(
        SqlAuthRepository(db),
        mailer,
        "me@example.com",
        t0 + timedelta(seconds=61),
        secret=get_settings().secret_key.get_secret_value().encode(),
    )
    new = re.findall(r"\d{6}", mailer.sent[1].text)[0]
    if old != new:
        assert verify_code(
            SqlAuthRepository(db),
            "me@example.com",
            old,
            t0 + timedelta(seconds=62),
            secret=get_settings().secret_key.get_secret_value().encode(),
        ) is (VerifyError.INVALID)
    assert isinstance(
        verify_code(
            SqlAuthRepository(db),
            "me@example.com",
            new,
            t0 + timedelta(seconds=63),
            secret=get_settings().secret_key.get_secret_value().encode(),
        ),
        User,
    )


def test_hourly_limit(db: Session) -> None:
    mailer = MemoryMailer()
    t0 = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
    for i in range(8):
        request_code(
            SqlAuthRepository(db),
            mailer,
            "me@example.com",
            t0 + timedelta(minutes=2 * i),
            secret=get_settings().secret_key.get_secret_value().encode(),
        )
    assert len(mailer.sent) == 5


def test_code_expires_after_10_minutes(db: Session) -> None:
    mailer = MemoryMailer()
    t0 = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
    request_code(
        SqlAuthRepository(db),
        mailer,
        "me@example.com",
        t0,
        secret=get_settings().secret_key.get_secret_value().encode(),
    )
    code = re.findall(r"\d{6}", mailer.sent[0].text)[0]
    late = t0 + timedelta(minutes=10, seconds=1)
    assert (
        verify_code(
            SqlAuthRepository(db),
            "me@example.com",
            code,
            late,
            secret=get_settings().secret_key.get_secret_value().encode(),
        )
        is VerifyError.EXPIRED
    )


def test_five_attempts_then_locked(env: Env) -> None:
    env.client.post(
        "/api/auth/request", json={"email": "me@example.com", "privacy": True, "pd_consent": True}
    )
    good = env.code()
    wrong = "000000" if good != "000000" else "111111"
    details = [
        env.client.post(
            "/api/auth/verify",
            json={"email": "me@example.com", "code": wrong, "privacy": True, "pd_consent": True},
        ).json()["detail"]
        for _ in range(5)
    ]
    assert details == ["code_invalid"] * 4 + ["code_too_many_attempts"]
    r = env.client.post(
        "/api/auth/verify",
        json={"email": "me@example.com", "code": good, "privacy": True, "pd_consent": True},
    )
    assert r.json()["detail"] == "code_too_many_attempts"
    assert env.client.get("/api/auth/me").status_code == 401


def test_code_works_once(env: Env) -> None:
    env.login("me@example.com")
    code = env.code()
    env.client.cookies.clear()
    r = env.client.post(
        "/api/auth/verify",
        json={"email": "me@example.com", "code": code, "privacy": True, "pd_consent": True},
    )
    assert r.json()["detail"] == "code_expired"


def test_code_for_other_email_fails(env: Env) -> None:
    env.client.post(
        "/api/auth/request", json={"email": "me@example.com", "privacy": True, "pd_consent": True}
    )
    r = env.client.post(
        "/api/auth/verify",
        json={"email": "evil@example.com", "code": env.code(), "privacy": True, "pd_consent": True},
    )
    assert r.status_code == 400


def test_same_user_on_second_login(env: Env) -> None:
    env.login("me@example.com")
    env.client.cookies.clear()
    env.login("ME@example.com")
    assert env.db.scalar(select(func.count()).select_from(User)) == 1


def test_draft_moves_to_account(env: Env) -> None:
    env.db.add(template(id=1, slug="noir", title="Нуар", prompt="p", price_kopecks=25000))
    pid = uuid.uuid4()
    env.db.add(
        Photo(
            id=pid,
            draft_token_hash=token_hash(DRAFT),
            s3_key="k",
            width=1,
            height=1,
            size_bytes=1,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    env.db.commit()
    env.client.cookies.set(DRAFT_COOKIE, DRAFT)
    env.login("me@example.com")
    user = env.db.scalars(select(User)).one()
    assert env.db.get(Photo, pid).user_id == user.id  # type: ignore[union-attr]
    assert env.db.scalar(select(func.count()).select_from(Order)) == 0


def test_logout(env: Env) -> None:
    env.login()
    assert env.client.post("/api/auth/logout").status_code == 204
    assert env.store.items == {}
    assert env.client.get("/api/auth/me").status_code == 401


def test_new_session_on_each_login(env: Env) -> None:
    env.login()
    first = env.client.cookies.get(SESSION_COOKIE)
    env.login()
    assert env.client.cookies.get(SESSION_COOKIE) != first
    assert len(env.store.items) == 1


def test_csrf_required_when_logged_in(env: Env) -> None:
    env.login()
    body = {"photo_inputs": {"photo": [str(uuid.uuid4())]}, "product_slug": "noir"}
    r = env.client.post("/api/orders", json=body)
    assert r.status_code == 403
    assert r.json()["detail"] == "csrf_failed"
    r = env.client.post("/api/orders", json=body, headers={CSRF_HEADER: "wrong"})
    assert r.status_code == 403
    token = env.client.cookies.get(CSRF_COOKIE) or ""
    r = env.client.post("/api/orders", json=body, headers={CSRF_HEADER: token})
    assert r.status_code == 404  # CSRF пройден, дальше обычная проверка фото


def test_mail_failure_lets_retry_at_once(env: Env) -> None:
    class Broken:
        def send(self, mail: Mail) -> None:
            raise MailError("down")

    env.client.app.dependency_overrides[get_mailer] = lambda: Broken()  # type: ignore[attr-defined]
    r = env.client.post(
        "/api/auth/request", json={"email": "me@example.com", "privacy": True, "pd_consent": True}
    )
    assert r.status_code == 503
    assert r.json()["detail"] == "mail_unavailable"
    env.client.app.dependency_overrides[get_mailer] = lambda: env.mailer  # type: ignore[attr-defined]
    assert (
        env.client.post(
            "/api/auth/request",
            json={"email": "me@example.com", "privacy": True, "pd_consent": True},
        ).status_code
        == 200
    )
    assert len(env.mailer.sent) == 1
    assert challenges(env.db) == 2


def test_consent_required(env: Env) -> None:
    r = env.client.post("/api/auth/request", json={"email": "me@example.com"})
    assert r.status_code == 422
    assert r.json()["detail"] == "privacy_required"
    r = env.client.post("/api/auth/request", json={"email": "me@example.com", "privacy": True})
    assert r.json()["detail"] == "consent_required"
    r = env.client.post("/api/auth/request", json={"email": "me@example.com", "pd_consent": True})
    assert r.json()["detail"] == "privacy_required"
    assert env.mailer.sent == []
    env.client.post(
        "/api/auth/request", json={"email": "me@example.com", "privacy": True, "pd_consent": True}
    )
    r = env.client.post(
        "/api/auth/verify", json={"email": "me@example.com", "code": env.code(), "privacy": True}
    )
    assert r.json()["detail"] == "consent_required"


def test_consent_recorded_once_per_version(env: Env) -> None:
    env.login()
    env.client.cookies.clear()
    env.login()
    rows = env.db.scalars(select(Consent)).all()
    assert sorted(c.document for c in rows) == ["pd_consent", "privacy"]


def test_login_code_mail_has_branded_html() -> None:
    from app.application.auth.mail import login_code_mail

    mail = login_code_mail("a@b.ru", "369124")
    assert mail.subject == "Код входа в MyFace Style: 369124"
    assert "369124" in mail.text
    assert mail.html is not None
    assert ">369124</div>" in mail.html  # одной строкой, чтобы код копировался целиком
    assert "https://myfacestyle.ru/mail/logo.png" in mail.html
    assert "Videograph" not in mail.html + mail.text + mail.subject
    assert "#fff6ee" in mail.html  # paper сайта
    assert "#ff3d7f" in mail.html  # accent
    assert "my video" not in (mail.html or "").lower()


def test_session_of_deleted_user_is_guest(env: Env) -> None:
    token = env.store.create(uuid.uuid4(), 3600)
    env.client.cookies.set(SESSION_COOKIE, token)
    assert env.client.get("/api/auth/me").status_code == 401
    assert env.store.get(token) is None
