"""Число процессов API и воркера: из окружения или с числа ядер сервера."""

from __future__ import annotations

import os


def cpu_processes(env_name: str) -> int:
    raw = os.environ.get(env_name)
    if raw is not None and raw.strip() != "":
        return max(1, int(raw))
    return max(1, os.cpu_count() or 1)


def api_workers() -> int:
    return cpu_processes("VG_API_WORKERS")


def worker_concurrency() -> int:
    return cpu_processes("VG_WORKER_CONCURRENCY")
