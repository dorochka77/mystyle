"""Уведомления владельцу в Telegram: оплаты, пробы, сводки и сбои.

Отправка в фоне и без исключений наружу: Telegram не должен ронять оплату или разбор.
В сообщениях номер заказа, почта клиента (просьба Jaja 11.12), сумма и код ошибки. Фото не шлём.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

API = "https://api.telegram.org/bot{token}/sendMessage"
# Одинаковые сбои (например, лежит RouterAI) шлём не чаще раза в 10 минут.
COOLDOWN_SECONDS = 600
_last_sent: dict[str, float] = {}
_lock = threading.Lock()

PHOTO_REJECT_LABELS: dict[str, str] = {
    "no_face": "лицо не найдено",
    "many_faces": "в кадре больше одного лица",
    "face_small": "лицо слишком мелкое или далеко",
    "blur": "фото смазано",
    "bad_light": "неподходящий свет",
    "photo_empty": "пустой файл",
    "photo_too_big": "файл слишком большой",
    "photo_unsupported_format": "неподдерживаемый формат файла",
    "photo_broken": "повреждённый файл",
    "photo_too_many_pixels": "слишком большое разрешение",
    "photo_too_small": "фото слишком маленькое",
    "photo_bad_aspect": "неподходящие пропорции кадра",
    "check_failed": "сбой проверки фото",
}

LIMIT_REASON_LABELS: dict[str, str] = {
    "device_limit": "устройство",
    "face_duplicate": "дубликат лица",
    "ip_rate_limit": "IP",
    "daily_budget": "дневной лимит",
    "disabled": "выключено",
}


def photo_reject_ru(code: str | None) -> str:
    """Понятная русская причина отказа проверки фото для уведомлений владельцу."""
    if not code:
        return "неизвестная причина"
    return PHOTO_REJECT_LABELS.get(code, f"код {code}")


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


def _due(key: str | None, cooldown: int = COOLDOWN_SECONDS) -> bool:
    if key is None:
        return True
    now = time.monotonic()
    with _lock:
        last = _last_sent.get(key)
        if last is not None and now - last < cooldown:
            return False
        _last_sent[key] = now
        return True


def alert(
    text: str,
    *,
    dedupe: str | None = None,
    cooldown: int = COOLDOWN_SECONDS,
    wait: bool = False,
) -> None:
    """Отправить сообщение владельцу. dedupe: ключ для подавления повторов."""
    from app.infrastructure.config import get_settings

    s = get_settings()
    if s.telegram_bot_token is None or not s.telegram_chat_id:
        return
    if not _due(dedupe, cooldown=cooldown):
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


def safe_alert(
    text: str,
    *,
    dedupe: str | None = None,
    cooldown: int = COOLDOWN_SECONDS,
    wait: bool = False,
) -> None:
    try:
        alert(text, dedupe=dedupe, cooldown=cooldown, wait=wait)
    except Exception:
        log.warning("telegram alert skipped", exc_info=True)


def daily_funnel_summary_text(
    session: Session,
    *,
    now: datetime | None = None,
    budget_rub: int = 200,
) -> str:
    """Вечерняя сводка воронки и бесплатных мини-разборов за текущие московские сутки."""
    from app.application.funnel import service as funnel
    from app.infrastructure.persistence.models import FreePreview

    now = now or datetime.now(UTC)
    day = funnel.moscow_day(now)
    st = funnel.stats(session, "today", now=now)

    limit_reason_expr = func.coalesce(FreePreview.limit_reason, literal_column("'unknown'"))
    limit_rows = session.execute(
        select(limit_reason_expr, func.count())
        .where(FreePreview.day == day, FreePreview.status == "limited")
        .group_by(limit_reason_expr)
    ).all()
    if limit_rows:
        limits_detail = ", ".join(
            f"{LIMIT_REASON_LABELS.get(str(reason), str(reason))}: {int(cnt)}"
            for reason, cnt in limit_rows
        )
    else:
        limits_detail = "нет"

    spent_kopecks = int(
        session.scalar(
            select(func.coalesce(func.sum(FreePreview.cost_kopecks), 0)).where(
                FreePreview.day == day,
                FreePreview.status.in_(("queued", "running", "succeeded")),
            )
        )
        or 0
    )
    spent_rub = spent_kopecks / 100

    return "\n".join(
        [
            f"📊 Сводка за {day} (МСК)",
            (
                f"Сайт: {st.site} · Загрузка: {st.upload_page}"
                f" · Фото: {st.uploaded} (отказов: {st.photo_rejected})"
            ),
            f"Мини-разборы: запущено {st.free_preview_started}, готово {st.free_preview_ready}",
            f"Отказы по лимитам: {st.free_preview_limited} ({limits_detail})",
            f"С пробы к оплате: {st.free_preview_to_pay} · Открыли оплату: {st.pay_step_opened}",
            f"Оплатили: {st.paid_users} · Выручка: {st.revenue_kopecks / 100:g} ₽",
            f"Потрачено на пробы: {spent_rub:.1f} ₽ из {budget_rub} ₽",
        ]
    )
