import importlib


def test_redis_transport_importable() -> None:
    """Worker падал без зависимостей redis-транспорта kombu."""
    importlib.import_module("kombu.transport.redis")


def test_worker_settings_survive_crash() -> None:
    from app.infrastructure.celery_app import celery_app

    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.task_reject_on_worker_lost is True
    assert celery_app.conf.worker_prefetch_multiplier == 1
