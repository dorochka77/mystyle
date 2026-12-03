"""Уведомления ЮKassa. Единственный путь, которым заказ становится оплаченным.

Проверка по документации ЮKassa: адрес отправителя из официального списка, затем платёж
или возврат перечитывается у ЮKassa по идентификатору из уведомления. Тело уведомления
статусом не считается. Повтор уведомления ничего не удваивает.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import (
    OrdersDB,
    ProviderDep,
    ReceiptsDep,
    RefundsDB,
    SettingsDep,
    get_orders_reopener,
)
from app.application.orders.payments import Reopener, confirm_from_provider
from app.application.payments.refunds import confirm_refund_from_provider
from app.domain.errors import NotFoundError, UnavailableError
from app.domain.payments.notifications import trusted_source
from app.domain.payments.provider import ProviderError

router = APIRouter(prefix="/payments", tags=["payments"])

Reopen = Annotated[Reopener | None, Depends(get_orders_reopener)]


class NotificationObject(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = Field(min_length=1, max_length=64)


class Notification(BaseModel):
    """Тело уведомления ЮKassa. Из него берём только событие и идентификатор объекта."""

    model_config = ConfigDict(
        extra="allow",
        json_schema_extra={
            "examples": [
                {
                    "type": "notification",
                    "event": "payment.succeeded",
                    "object": {"id": "2f3e8c9a-000f-5000-9000-1b2c3d4e5f60"},
                }
            ]
        },
    )
    type: Literal["notification"]
    event: str = Field(max_length=64, examples=["payment.succeeded"])
    object: NotificationObject


class NotificationAck(BaseModel):
    status: Literal["applied", "ignored"]


@router.post(
    "/yookassa/webhook",
    operation_id="payments_yookassa_webhook",
    summary="Уведомление ЮKassa о платеже или возврате",
    description=(
        "Доступ: только адреса ЮKassa из официального списка, иначе 404. Cookie и CSRF "
        "не нужны. 200 — уведомление принято (применено или не наше). 503 — ЮKassa "
        "не ответила при перечитывании, она повторит уведомление сама."
    ),
    responses={
        404: {"description": "Отправитель не ЮKassa"},
        503: {"description": "ЮKassa недоступна, уведомление будет повторено"},
    },
)
def yookassa_webhook(
    body: Notification,
    request: Request,
    settings: SettingsDep,
    orders: OrdersDB,
    refunds: RefundsDB,
    provider: ProviderDep,
    receipts: ReceiptsDep,
    reopen: Reopen = None,
) -> NotificationAck:
    source = request.client.host if request.client else None
    if not trusted_source(source, settings.yookassa_webhook_networks):
        # Не подсказываем постороннему, что здесь есть приёмник.
        raise NotFoundError("not_found")
    try:
        if body.event.startswith("payment."):
            applied = confirm_from_provider(
                orders, provider, body.object.id, receipts, reopen=reopen
            )
        elif body.event.startswith("refund."):
            applied = confirm_refund_from_provider(refunds, provider, body.object.id)
        else:
            applied = False
    except ProviderError as e:
        raise UnavailableError("payment_provider_unavailable") from e
    return NotificationAck(status="applied" if applied else "ignored")
