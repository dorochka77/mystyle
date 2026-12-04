"""Вход по коду из письма: 6 цифр, 10 минут, 5 попыток, повтор через 60 секунд."""

import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from app.application.auth.mail import Mailer, MailError, login_code_mail
from app.application.auth.ports import Repository
from app.domain.auth.codes import code_hash, email_hash, new_code, normalize_email
from app.domain.auth.entities import Consent, LoginChallenge, User
from app.domain.errors import (
    AppError,
    LoginRequiredError,
    RejectedError,
    UnavailableError,
)
from app.domain.photos.drafts import token_hash as draft_hash
from app.domain.photos.drafts import valid_token

log = logging.getLogger(__name__)

CODE_TTL = timedelta(minutes=10)
RESEND_AFTER = timedelta(seconds=60)
MAX_ATTEMPTS = 5
MAX_CODES_PER_HOUR = 5


class VerifyError(StrEnum):
    INVALID = "code_invalid"
    EXPIRED = "code_expired"
    TOO_MANY = "code_too_many_attempts"


@dataclass(frozen=True)
class RequestResult:
    resend_after_s: int


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _latest(session: Repository, ehash: str, lock: bool = False) -> LoginChallenge | None:
    return session.latest_challenge(ehash, lock)


def request_code(
    session: Repository, mailer: Mailer, email: str, now: datetime | None = None, *, secret: bytes
) -> RequestResult:
    """Ответ одинаковый для любого адреса: по нему нельзя узнать, есть ли аккаунт."""
    now = now or datetime.now(UTC)
    ehash = email_hash(email, secret=secret)
    last = _latest(session, ehash, lock=True)
    if last is not None and _aware(last.resend_after) > now:
        session.rollback()
        return RequestResult(int((_aware(last.resend_after) - now).total_seconds()) + 1)
    recent = session.recent_codes(ehash, now - timedelta(hours=1))
    if (recent or 0) >= MAX_CODES_PER_HOUR:
        session.rollback()
        return RequestResult(int(RESEND_AFTER.total_seconds()))
    # Старые коды этого адреса больше не действуют.
    session.consume_codes(ehash, now)
    cid = uuid.uuid4()
    code = new_code()
    session.add_loginchallenge(
        LoginChallenge(
            id=cid,
            email_hash=ehash,
            code_hash=code_hash(str(cid), code, secret=secret),
            attempts=0,
            expires_at=now + CODE_TTL,
            resend_after=now + RESEND_AFTER,
            created_at=now,
        )
    )
    session.commit()
    mailer.send(login_code_mail(email, code))
    return RequestResult(int(RESEND_AFTER.total_seconds()))


def verify_code(
    session: Repository, email: str, code: str, now: datetime | None = None, *, secret: bytes
) -> User | VerifyError:
    now = now or datetime.now(UTC)
    ehash = email_hash(email, secret=secret)
    ch = _latest(session, ehash, lock=True)
    if ch is None or _aware(ch.expires_at) <= now:
        session.rollback()
        return VerifyError.EXPIRED
    if ch.attempts >= MAX_ATTEMPTS:
        session.rollback()
        return VerifyError.TOO_MANY
    if not secrets.compare_digest(ch.code_hash, code_hash(str(ch.id), code, secret=secret)):
        ch.attempts += 1
        session.commit()
        return VerifyError.TOO_MANY if ch.attempts >= MAX_ATTEMPTS else VerifyError.INVALID
    ch.consumed_at = now
    user = session.user_by_email(email)
    if user is None:
        user = User(id=uuid.uuid4(), email=email)
        user = session.add_user(user)
    session.commit()
    return user


def attach_draft(session: Repository, user_id: uuid.UUID, draft_hash: str) -> None:
    session.attach_anonymous_media(user_id, draft_hash)
    session.commit()


# Версии документов. Меняем при каждой правке текста: согласие даётся на конкретную редакцию.
DOCUMENTS = {"privacy": "2026-12-04", "pd_consent": "2026-12-04"}


def record_consent(session: Repository, user_id: uuid.UUID, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    for doc, version in DOCUMENTS.items():
        exists = session.consent_exists(user_id, doc, version)
        if exists is None:
            session.add_consent(
                Consent(user_id=user_id, document=doc, version=version, accepted_at=now)
            )
    session.commit()


# Сценарии входа целиком: их вызывает HTTP-слой.


def _require_consents(privacy: bool, pd_consent: bool) -> None:
    if not privacy:
        raise RejectedError("privacy_required")
    if not pd_consent:
        raise RejectedError("consent_required")


def _email(raw: str) -> str:
    email = normalize_email(raw)
    if email is None:
        raise RejectedError("email_invalid")
    return email


def start_login(
    session: Repository,
    mailer: Mailer,
    raw_email: str,
    *,
    privacy: bool,
    pd_consent: bool,
    secret: bytes,
) -> RequestResult:
    """Две отдельные галочки: политика и согласие на обработку ПДн. Без обеих код не шлём."""
    _require_consents(privacy, pd_consent)
    email = _email(raw_email)
    try:
        return request_code(session, mailer, email, secret=secret)
    except MailError as e:
        # Письмо не ушло: код гасим, чтобы можно было сразу запросить новый.
        session.rollback()
        session.consume_codes(email_hash(email, secret=secret), datetime.now(UTC))
        session.commit()
        log.error("login mail failed: %s", e)
        raise UnavailableError("mail_unavailable") from e


def finish_login(
    session: Repository,
    raw_email: str,
    code: str,
    *,
    privacy: bool,
    pd_consent: bool,
    draft: str | None,
    secret: bytes,
) -> User:
    """Проверяет код, записывает согласие и привязывает черновик браузера к аккаунту."""
    _require_consents(privacy, pd_consent)
    result = verify_code(session, _email(raw_email), code, secret=secret)
    if not isinstance(result, User):
        raise AppError(result.value)
    record_consent(session, result.id)
    if valid_token(draft):
        attach_draft(session, result.id, draft_hash(draft or ""))
    return result


def current_user(session: Repository, user_id: uuid.UUID | None) -> User:
    user = session.get_user(user_id) if user_id else None
    if user is None:
        raise LoginRequiredError("login_required")
    return user
