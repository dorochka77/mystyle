"""Сценарии чтения админки. Все выборки ограничены и не изменяют финансовые данные."""

import uuid
from datetime import UTC, datetime, timedelta, timezone
from typing import Protocol

from app.domain.reporting.projections import (
    GenerationDetail,
    GenerationRow,
    Page,
    PaymentRow,
    Summary,
    UserOrderRow,
    UserRow,
)


class ReportingRepository(Protocol):
    def summary(
        self, since: datetime | None = None, money_since: datetime | None = None
    ) -> Summary: ...
    def users(self, search: str, limit: int, offset: int) -> Page[UserRow]: ...
    def payments(self, search: str, status: str, limit: int, offset: int) -> Page[PaymentRow]: ...
    def user_orders(self, user_id: uuid.UUID, limit: int, offset: int) -> Page[UserOrderRow]: ...
    def generations(
        self, search: str, status: str, limit: int, offset: int
    ) -> Page[GenerationRow]: ...
    def order_detail(self, order_id: uuid.UUID) -> GenerationDetail | None: ...
    def product_checks(self, product_id: int) -> list[GenerationDetail]: ...
    def order_video_key(self, order_id: uuid.UUID) -> str | None: ...
    def order_photo_key(self, order_id: uuid.UUID, position: int) -> str | None: ...
    def payment(self, payment_id: uuid.UUID) -> PaymentRow | None: ...


MOSCOW = timezone(timedelta(hours=3))
PERIODS = ("today", "week", "month", "all")


def period_start(period: str, now: datetime) -> datetime | None:
    if period == "today":
        local = now.astimezone(MOSCOW)
        return local.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        return now - timedelta(days=7)
    if period == "month":
        return now - timedelta(days=30)
    return None


class Reporting:
    def __init__(self, repository: ReportingRepository) -> None:
        self.repository = repository

    def summary(
        self,
        period: str = "all",
        now: datetime | None = None,
        money_since: datetime | None = None,
    ) -> Summary:
        """Период: today (с полуночи по Москве), week, month (7 и 30 суток), all."""
        return self.repository.summary(
            period_start(period, now or datetime.now(UTC)), money_since
        )

    def users(self, search: str, limit: int, offset: int) -> Page[UserRow]:
        return self.repository.users(search.strip(), limit, offset)

    def payments(self, search: str, status: str, limit: int, offset: int) -> Page[PaymentRow]:
        return self.repository.payments(search.strip(), status, limit, offset)

    def user_orders(self, user_id: uuid.UUID, limit: int, offset: int) -> Page[UserOrderRow]:
        """Заказы пользователя, новые сверху. Страница, а не молчаливый хвост."""
        return self.repository.user_orders(user_id, limit, offset)

    def generations(self, search: str, status: str, limit: int, offset: int) -> Page[GenerationRow]:
        """Генерации всех покупателей, новые сверху. status пустой — все состояния."""
        return self.repository.generations(search.strip(), status, limit, offset)

    def order_detail(self, order_id: uuid.UUID) -> GenerationDetail | None:
        """Карточка заказа: промпт, расход и входные фото. None — заказа нет."""
        return self.repository.order_detail(order_id)

    def product_checks(self, product_id: int) -> list[GenerationDetail]:
        """Админские проверки товара, новые сверху."""
        return self.repository.product_checks(product_id)

    def order_video_key(self, order_id: uuid.UUID) -> str | None:
        """Ключ готового ролика заказа в хранилище, либо None, если ролика нет."""
        return self.repository.order_video_key(order_id)

    def order_photo_key(self, order_id: uuid.UUID, position: int) -> str | None:
        """Ключ входного фото заказа. None — нет такого кадра или файл уже стёрт."""
        return self.repository.order_photo_key(order_id, position)

    def payment(self, payment_id: uuid.UUID) -> PaymentRow | None:
        """Одна запись платежа для карточки. None — записи нет."""
        return self.repository.payment(payment_id)
