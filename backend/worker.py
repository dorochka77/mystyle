"""Вход worker и планировщика Celery: `celery -A worker ...`."""

from app.infrastructure.celery_app import celery_app

__all__ = ["celery_app"]
