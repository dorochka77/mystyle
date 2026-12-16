"""Доставка разборов воркеру: без пустых дублей и с мгновенным продолжением после OOM."""

from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from typing import Any

import pytest

from app.infrastructure import celery_app


class FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def exists(self, key: str) -> int:
        return int(key in self.data)

    def set(self, key: str, value: str, nx: bool = False, ex: int | None = None) -> bool:
        if nx and key in self.data:
            return False
        self.data[key] = value
        return True

    def get(self, key: str) -> bytes | None:
        v = self.data.get(key)
        return None if v is None else v.encode()

    def delete(self, *keys: str) -> int:
        return sum(self.data.pop(k, None) is not None for k in keys)


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(celery_app.process_razbor, "delay", lambda rid: calls.append(rid))
    return calls


def test_dispatch_sends_each_report_once(sent: list[str]) -> None:
    redis = FakeRedis()
    a, b = uuid.uuid4(), uuid.uuid4()
    assert celery_app.dispatch_razbors([a, b], redis) == 2  # type: ignore[arg-type]
    # Следующий проход планировщика через 15 с: задачи уже в очереди, дублей нет.
    assert celery_app.dispatch_razbors([a, b], redis) == 0  # type: ignore[arg-type]
    assert sent == [str(a), str(b)]


def test_dispatch_skips_report_that_is_being_drawn(sent: list[str]) -> None:
    redis = FakeRedis()
    busy = uuid.uuid4()
    redis.set(f"vg:razbor:{busy}", "token")
    assert celery_app.dispatch_razbors([busy], redis) == 0  # type: ignore[arg-type]
    assert sent == []


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> list[uuid.UUID]:
    requeued: list[uuid.UUID] = []

    class Repo:
        def __init__(self, session: Any) -> None:
            pass

        def requeue_running(self, rid: uuid.UUID) -> None:
            requeued.append(rid)

        def commit(self) -> None:
            pass

    @contextmanager
    def session() -> Any:
        yield object()

    monkeypatch.setattr("app.infrastructure.persistence.session.get_sessionmaker", lambda: session)
    monkeypatch.setattr("app.infrastructure.razbor.repository.SqlRepository", Repo)
    return requeued


def test_dead_worker_lock_is_released_and_report_requeued_at_once(
    monkeypatch: pytest.MonkeyPatch, sent: list[str], db: list[uuid.UUID]
) -> None:
    alerts: list[str] = []
    monkeypatch.setattr("app.infrastructure.alerts.safe_alert", lambda t, **kw: alerts.append(t))
    redis = FakeRedis()
    rid = uuid.uuid4()
    dead_pid = 2**22 + 7  # такого процесса нет
    redis.set(f"vg:razbor:{rid}", "token-of-dead-process")
    redis.set(f"vg:razbor-sent:{rid}", "1")
    redis.set(celery_app._owner_key(), f"{rid}:{dead_pid}")

    assert celery_app.recover_dead_razbor(redis) == str(rid)  # type: ignore[arg-type]
    assert db == [rid]
    assert sent == [str(rid)]
    assert not redis.exists(celery_app._owner_key())
    assert len(alerts) == 1
    assert "упал" in alerts[0]


def test_live_owner_is_left_alone(sent: list[str], db: list[uuid.UUID]) -> None:
    redis = FakeRedis()
    rid = uuid.uuid4()
    redis.set(f"vg:razbor:{rid}", "token")
    redis.set(celery_app._owner_key(), f"{rid}:{os.getppid()}")
    assert celery_app.recover_dead_razbor(redis) is None  # type: ignore[arg-type]
    assert redis.exists(f"vg:razbor:{rid}")
    assert db == []
    assert sent == []


def test_no_owner_means_nothing_to_recover(sent: list[str]) -> None:
    assert celery_app.recover_dead_razbor(FakeRedis()) is None  # type: ignore[arg-type]
