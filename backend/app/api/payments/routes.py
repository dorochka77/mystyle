"""Уведомления Robokassa (ResultURL). Единственный путь, которым заказ становится оплаченным.

Проверка: адрес из официального списка Robokassa. Для RobokassaProvider дополнительно
подпись Пароль#2; в боевом режиме ещё OpStateExt. Повтор безопасен.
"""

import logging
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request, Response

from app.api.deps import (
    OrdersDB,
    ProviderDep,
    ReceiptsDep,
    RefundsDB,
    SettingsDep,
    get_orders_reopener,
    get_paid_kick,
)
from app.application.orders.payments import Reopener, confirm_from_provider, confirm_observed
from app.application.payments.refunds import confirm_refund_from_provider
from app.domain.errors import NotFoundError, UnavailableError
from app.domain.payments.notifications import trusted_source
from app.domain.payments.provider import ProviderError
from app.infrastructure.payments.robokassa import RobokassaProvider

router = APIRouter(prefix="/payments", tags=["payments"])

Reopen = Annotated[Reopener | None, Depends(get_orders_reopener)]
Kick = Annotated[Callable[[], None] | None, Depends(get_paid_kick)]
log = logging.getLogger(__name__)


def _kick(kick: Callable[[], None]) -> None:
    try:
        kick()
    except Exception:
        # Очередь недоступна: заказ подхватит планировщик через 15-30 секунд.
        log.warning("paid kick failed", exc_info=True)


@router.post(
    "/robokassa/result",
    operation_id="payments_robokassa_result",
    summary="ResultURL Robokassa об успешной оплате",
    description=(
        "Доступ: только адреса Robokassa из официального списка, иначе 404. "
        "Ответ при успехе — текст OK{InvId}."
    ),
    responses={
        404: {"description": "Отправитель не Robokassa или подпись неверна"},
        503: {"description": "Robokassa недоступна, уведомление будет повторено"},
    },
)
def robokassa_result(
    request: Request,
    background: BackgroundTasks,
    settings: SettingsDep,
    orders: OrdersDB,
    provider: ProviderDep,
    receipts: ReceiptsDep,
    OutSum: Annotated[str, Form()],
    InvId: Annotated[str, Form()],
    SignatureValue: Annotated[str, Form()] = "",
    Shp_attempt: Annotated[str, Form()] = "",
    reopen: Reopen = None,
    kick: Kick = None,
) -> Response:
    source = request.client.host if request.client else None
    if not trusted_source(source, settings.robokassa_webhook_networks):
        raise NotFoundError("not_found")
    try:
        if isinstance(provider, RobokassaProvider):
            if not Shp_attempt or not provider.result_signature_ok(
                out_sum=OutSum,
                inv_id=InvId,
                signature=SignatureValue,
                shp_attempt=Shp_attempt,
            ):
                raise NotFoundError("not_found")
            if provider.test_mode:
                observed = provider.payment_from_result(
                    out_sum=OutSum, inv_id=InvId, shp_attempt=Shp_attempt
                )
                confirm_observed(orders, observed, receipts, reopen=reopen)
            else:
                confirm_from_provider(orders, provider, InvId, receipts, reopen=reopen)
        else:
            # Тестовый FakeProvider: id платежа = InvId, статус читаем у фейка.
            confirm_from_provider(orders, provider, InvId, receipts, reopen=reopen)
    except ProviderError as e:
        raise UnavailableError("payment_provider_unavailable") from e
    if kick is not None:
        # Ответ Robokassa не ждёт очереди; разбор стартует сразу, а не через 15-30 с.
        background.add_task(_kick, kick)
    return Response(content=f"OK{InvId}", media_type="text/plain")


@router.post(
    "/robokassa/refund-hook",
    operation_id="payments_robokassa_refund_hook",
    summary="Служебное уведомление о возврате (опрос API / тесты)",
    description=(
        "Robokassa не шлёт возвраты на ResultURL. Хук для сверки возврата по id "
        "(тесты и будущий poll). Только адреса Robokassa."
    ),
    responses={
        404: {"description": "Отправитель не Robokassa"},
        503: {"description": "Провайдер недоступен"},
    },
)
def robokassa_refund_hook(
    request: Request,
    settings: SettingsDep,
    refunds: RefundsDB,
    provider: ProviderDep,
    RefundId: Annotated[str, Form()],
) -> Response:
    source = request.client.host if request.client else None
    if not trusted_source(source, settings.robokassa_webhook_networks):
        raise NotFoundError("not_found")
    try:
        confirm_refund_from_provider(refunds, provider, RefundId)
    except ProviderError as e:
        raise UnavailableError("payment_provider_unavailable") from e
    return Response(content=f"OK{RefundId}", media_type="text/plain")
