"""Concrete SQL queries; transaction decisions stay in application use cases."""

import uuid
from datetime import datetime

from sqlalchemy import func, select, update

from app.domain.auth.entities import Consent as ConsentRecord
from app.domain.auth.entities import LoginChallenge as LoginChallengeRecord
from app.domain.auth.entities import User as UserRecord
from app.infrastructure.persistence.models import (
    Consent,
    LoginChallenge,
    Order,
    Photo,
    User,
)
from app.infrastructure.persistence.transactions import SqlTransaction


class SqlRepository(SqlTransaction):
    def latest_challenge(self, ehash: str, lock: bool = False) -> LoginChallengeRecord | None:
        stmt = (
            select(LoginChallenge)
            .where(LoginChallenge.email_hash == ehash, LoginChallenge.consumed_at.is_(None))
            .order_by(LoginChallenge.created_at.desc())
            .limit(1)
        )
        if lock:
            stmt = stmt.with_for_update()
        return self.session.scalars(stmt).first()

    def recent_codes(self, ehash: str, since: datetime) -> int | None:
        return self.session.scalar(
            select(func.count())
            .select_from(LoginChallenge)
            .where(LoginChallenge.email_hash == ehash, LoginChallenge.created_at > since)
        )

    def consume_codes(self, ehash: str, now: datetime) -> None:
        self.session.execute(
            update(LoginChallenge)
            .where(LoginChallenge.email_hash == ehash, LoginChallenge.consumed_at.is_(None))
            .values(consumed_at=now)
        )

    def user_by_email(self, email: str) -> UserRecord | None:
        return self.session.scalars(select(User).where(User.email == email)).first()

    def attach_anonymous_media(self, user_id: uuid.UUID, draft_hash: str) -> None:
        for model in (Photo, Order):
            identifiers = self.session.scalars(
                select(model.id)
                .where(model.draft_token_hash == draft_hash, model.user_id.is_(None))
                .order_by(model.id)
                .with_for_update()
            ).all()
            if identifiers:
                self.session.execute(
                    update(model)
                    .where(model.id.in_(identifiers), model.user_id.is_(None))
                    .values(user_id=user_id)
                )

    def consent_exists(self, user_id: uuid.UUID, doc: str, version: str) -> uuid.UUID | None:
        return self.session.scalar(
            select(Consent.id).where(
                Consent.user_id == user_id, Consent.document == doc, Consent.version == version
            )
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

    def add_consent(self, record: ConsentRecord) -> ConsentRecord:
        return self._persist(record, Consent)

    def add_user(self, record: UserRecord) -> UserRecord:
        return self._persist(record, User)

    def add_loginchallenge(self, record: LoginChallengeRecord) -> LoginChallengeRecord:
        return self._persist(record, LoginChallenge)
