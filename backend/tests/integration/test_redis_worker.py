"""Проверка реального распределённого замка, без внешних API и денег."""

import os
import uuid

import pytest
from pydantic import RedisDsn
from redis.exceptions import ConnectionError as RedisConnectionError

URL = os.getenv("VG_INTEGRATION_REDIS_URL")
pytestmark = pytest.mark.skipif(not URL, reason="VG_INTEGRATION_REDIS_URL not set")


def test_job_lock_is_exclusive_and_releases_only_its_token(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.infrastructure.celery_app import job_lock, settings

    assert URL is not None
    monkeypatch.setattr(settings, "redis_url", RedisDsn(URL))
    job_id = str(uuid.uuid4())
    with job_lock("integration", job_id) as first:
        assert first
        with job_lock("integration", job_id) as duplicate:
            assert not duplicate
        # Неудачный конкурент не снял замок первого.
        with job_lock("integration", job_id) as another:
            assert not another
    with job_lock("integration", job_id) as after_release:
        assert after_release


def test_no_worker_execution_without_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.infrastructure.celery_app import job_lock, settings

    monkeypatch.setattr(settings, "redis_url", RedisDsn("redis://127.0.0.1:1/0"))
    with pytest.raises(RedisConnectionError), job_lock("integration", str(uuid.uuid4())):
        pytest.fail("A task must not run without its Redis lock")
