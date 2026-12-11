"""Уведомления владельцу в Telegram: оплаты и сбои.

Отправка в фоне и без исключений наружу: Telegram не должен ронять оплату или разбор.
В сообщениях номер заказа, почта клиента (просьба Jaja 11.12), сумма и код ошибки. Фото не шлём.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid

import httpx

log = logging.getLogger(__name__)

API = "https://api.telegram.org/bot{token}/sendMessage"
# Одинаковые сбои (например, лежит RouterAI) шлём не чаще раза в 10 минут.
COOLDOWN_SECONDS = 600
_last_sent: dict[str, float] = {}
_lock = threading.Lock()


def _send(token: str, chat_id: str, text: str) -> None:
    try:
        response = httpx.post(
            API.format(token=token),
            json={"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True},
            timeout=10,
        )
        response.raise_for_status()
    except Exception as exc:  # уведомление не важнее заказа
        # Текст исключения httpx содержит URL с токеном, его не логируем.
        log.warning("telegram alert failed: %s", type(exc).__name__)


def _due(key: str | None) -> bool:
    if key is None:
        return True
    now = time.monotonic()
    with _lock:
        last = _last_sent.get(key)
        if last is not None and now - last < COOLDOWN_SECONDS:
            return False
        _last_sent[key] = now
        return True


def alert(text: str, *, dedupe: str | None = None, wait: bool = False) -> None:
    """Отправить сообщение владельцу. dedupe: ключ для подавления повторов."""
    from app.infrastructure.config import get_settings

    s = get_settings()
    if s.telegram_bot_token is None or not s.telegram_chat_id:
        return
    if not _due(dedupe):
        return
    token = s.telegram_bot_token.get_secret_value()
    worker = threading.Thread(target=_send, args=(token, s.telegram_chat_id, text), daemon=True)
    worker.start()
    if wait:
        worker.join(timeout=15)


def client_email(user_id: uuid.UUID | None) -> str:
    """Почта клиента для уведомления; отдельная сессия, чтобы не трогать транзакцию вызывающего."""
    if user_id is None:
        return "нет"
    try:
        from app.infrastructure.persistence.models import User
        from app.infrastructure.persistence.session import get_sessionmaker

        with get_sessionmaker()() as session:
            user = session.get(User, user_id)
            return (user.email if user else None) or "нет"
    except Exception:
        log.warning("alert client email lookup failed", exc_info=True)
        return "не удалось узнать"


def safe_alert(text: str, *, dedupe: str | None = None) -> None:
    try:
        alert(text, dedupe=dedupe)
    except Exception:
        log.warning("telegram alert skipped", exc_info=True)
