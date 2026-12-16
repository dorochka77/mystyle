"""Продолжение разбора после падения воркера, предел запусков, возврат в очередь."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.application.razbor.service import MAX_ATTEMPTS, Analysis, Drawn, process_report
from tests.test_razbor import FakeRepo, _deps, _order, _photo, _report

LOOKS = [{"key": k} for k in ("lob", "bob", "honey")]


class ClaimRepo(FakeRepo):
    """Как база: каждый захват увеличивает attempts."""

    def claim_report(self, report_id: uuid.UUID) -> uuid.UUID | None:
        claimed = super().claim_report(report_id)
        if claimed is not None:
            self.report.attempts = (self.report.attempts or 0) + 1
        return claimed


def _interrupted(order, done: dict[str, str], attempts: int = 1):
    r = _report(order)
    r.status, r.step = "queued", "draw"
    r.report = {"looks": LOOKS}
    r.image_keys = dict(done)
    r.images_done = len(done)
    r.images_total = 3
    r.attempts = attempts
    return r


def test_resume_uses_saved_analysis_and_skips_drawn_images(monkeypatch) -> None:
    monkeypatch.setattr("app.infrastructure.razbor.studio.prompt", lambda lk: lk["key"])
    photo = _photo()
    order = _order(photo.id)
    repo = ClaimRepo(_interrupted(order, {}), order, photo)
    repo.report.image_keys = {"lob": f"orders/{order.id}/razbor/lob.jpg"}
    calls: list[str] = []
    source_key = f"orders/{order.id}/razbor/draw_source.jpg"

    def load(key: str) -> bytes:
        return b"draw-src" if key == source_key else b"photo"

    def analyze(data: bytes) -> Analysis:
        calls.append("analyze")
        return Analysis(report={}, jobs=[], cost_kopecks=0)

    def draw(data: bytes, prompt: str) -> Drawn:
        calls.append(f"draw:{prompt}:{data.decode()}")
        return Drawn(b"img", 100)

    def prepare(data: bytes):
        calls.append("prepare")
        raise AssertionError("framing must not be paid again")

    deps = _deps(load_photo=load, analyze=analyze, draw=draw, prepare_for_draw=prepare)
    process_report(repo, deps, repo.report.id)
    r = repo.report
    assert "analyze" not in calls
    assert "prepare" not in calls
    assert sorted(c for c in calls if c.startswith("draw")) == [
        "draw:bob:draw-src",
        "draw:honey:draw-src",
    ]
    assert r.status == "succeeded"
    assert set(r.image_keys or {}) >= {"lob", "bob", "honey"}
    assert r.attempts == 2


def test_attempts_exhausted_fails_with_alert(monkeypatch) -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = ClaimRepo(_interrupted(order, {}, attempts=MAX_ATTEMPTS), order, photo)
    sent: list[str] = []
    monkeypatch.setattr(
        "app.infrastructure.alerts.safe_alert", lambda text, **kw: sent.append(text)
    )
    monkeypatch.setattr("app.infrastructure.alerts.client_email", lambda uid: "нет")
    called: list[str] = []
    deps = _deps(
        analyze=lambda d: called.append("analyze"), draw=lambda d, p: called.append("draw")
    )
    process_report(repo, deps, repo.report.id)
    assert called == []
    assert repo.report.status == "failed"
    assert repo.report.error == f"attempts_exhausted:{MAX_ATTEMPTS}"
    assert order.status == "failed"
    assert len(sent) == 1
    assert "повторы исчерпаны" in sent[0]
    assert str(order.id) in sent[0]


def test_third_attempt_still_runs(monkeypatch) -> None:
    monkeypatch.setattr("app.infrastructure.razbor.studio.prompt", lambda lk: lk["key"])
    photo = _photo()
    order = _order(photo.id)
    repo = ClaimRepo(_interrupted(order, {}, attempts=MAX_ATTEMPTS - 1), order, photo)
    deps = _deps(load_photo=lambda k: b"draw-src")
    process_report(repo, deps, repo.report.id)
    assert repo.report.attempts == MAX_ATTEMPTS
    assert repo.report.status == "succeeded"


def test_orphaned_running_report_without_lock_is_requeued(monkeypatch) -> None:
    """Процесс разбора убит: замка в Redis нет, отчёт сразу возвращается в очередь.
    Отчёт с живым замком не трогаем."""
    from app.infrastructure import celery_app

    orphan, locked = uuid.uuid4(), uuid.uuid4()

    class FakeRedis:
        def exists(self, key: str) -> int:
            return int(key == f"vg:razbor:{locked}")

        def delete(self, *keys: str) -> int:
            return 0

    monkeypatch.setattr(celery_app.Redis, "from_url", staticmethod(lambda url: FakeRedis()))

    class Repo:
        def __init__(self) -> None:
            self.requeued: list[uuid.UUID] = []
            self.commits = 0

        def running_report_ids(self, before: datetime) -> list[uuid.UUID]:
            assert before < datetime.now(UTC) - timedelta(seconds=30)
            return [orphan, locked]

        def requeue_running(self, rid: uuid.UUID) -> None:
            self.requeued.append(rid)

        def commit(self) -> None:
            self.commits += 1

    repo = Repo()
    celery_app._requeue_orphans(repo)
    assert repo.requeued == [orphan]
    assert repo.commits == 1


def test_lock_heartbeat_keeps_short_lock_alive_and_releases() -> None:
    import time

    from redis import Redis

    from app.infrastructure import celery_app

    try:
        redis = Redis.from_url("redis://localhost:6399/9")
        redis.ping()
    except Exception:
        pytest.skip("нужен локальный Redis на порту 6399")
    redis.flushdb()
    monkeypatch_url = "redis://localhost:6399/9"
    old = celery_app.settings.redis_url
    celery_app.settings.redis_url = monkeypatch_url
    try:
        rid = uuid.uuid4()
        with celery_app.job_lock("razbor", str(rid), timeout=2, heartbeat=1) as acquired:
            assert acquired
            time.sleep(3.5)
            # Без продления замок истёк бы через 2 с.
            assert redis.exists(f"vg:razbor:{rid}")
            with celery_app.job_lock("razbor", str(rid), timeout=2, heartbeat=1) as second:
                assert not second
        assert not redis.exists(f"vg:razbor:{rid}")
    finally:
        celery_app.settings.redis_url = old
