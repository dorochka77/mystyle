import os

from app.infrastructure.process_size import api_workers, worker_concurrency


def test_process_counts_follow_env(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("VG_API_WORKERS", "3")
    monkeypatch.setenv("VG_WORKER_CONCURRENCY", "7")
    assert api_workers() == 3
    assert worker_concurrency() == 7
    monkeypatch.setenv("VG_API_WORKERS", "0")
    assert api_workers() == 1


def test_process_counts_use_cpu_when_env_missing(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("VG_API_WORKERS", raising=False)
    monkeypatch.delenv("VG_WORKER_CONCURRENCY", raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    assert api_workers() == 4
    assert worker_concurrency() == 4
