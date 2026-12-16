"""Платежи заказа.

Оплата подтверждается уведомлением платёжки, после которого платёж перечитывается
у самой платёжки. Ответ на создание платежа лишь сохраняет его ID и ссылку на оплату.
Подстраховка: планировщик раз в полминуты перечитывает у платёжки свежие неоплаченные
платежи — заказ не зависнет, если ResultURL потерялся или не настроен. Статус
и тут берётся только из ответа платёжки.
"""

import logging
import secrets
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from app.application.config import AppConfig
from app.application.orders.ports import Repository
from app.application.receipts.ports import ReceiptsOutbox
from app.application.receipts.service import ensure_for_succeeded_payment
from app.domain.catalog.entities import Product
from app.domain.catalog.fields import Rendered
from app.domain.catalog.media import fingerprint
from app.domain.catalog.recipe import GenerationRecipe
from app.domain.errors import RejectedError
from app.domain.orders.entities import Order, OrderPhoto
from app.domain.orders.payment_policy import apply_payment
from app.domain.payments.entities import PaymentAttempt
from app.domain.payments.provider import PaymentProvider, ProviderError, ProviderPayment
from app.domain.photos.entities import Photo
from app.domain.photos.status import is_ready
from app.domain.razbor.entities import colors_marker, razbor_marker

log = logging.getLogger(__name__)


class PaymentUnavailableError(Exception):
    """Платёжка сейчас не ответила. Повтор безопасен: ключ идемпотентности тот же."""


Reopener = Callable[[], AbstractContextManager["Repository"]]


def _close_repo_connection(session: Repository) -> None:
    """Отдать соединение в пул на время ожидания платёжки.

    Объекты отвязываем: иначе конец HTTP-запроса мог бы записать в БД старые поля
    поверх уже применённого в новой сессии результата. Саму сессию не закрываем —
    её закроет запрос.
    """
    sa = getattr(session, "session", None)
    if sa is None:
        return
    if sa.in_transaction():
        sa.commit()
    sa.expunge_all()


def last_attempt(session: Repository, order: Order) -> PaymentAttempt | None:
    return session.last_attempt(order.id)


def _apply(
    session: Repository,
    order: Order,
    attempt: PaymentAttempt,
    p: ProviderPayment,
    receipts: ReceiptsOutbox | None = None,
) -> None:
    # Сериализуем применение GET/POST: запоздавший pending не затрёт succeeded.
    session.get_order(order.id, with_for_update=True, populate_existing=True)
    session.get_paymentattempt(attempt.id, with_for_update=True, populate_existing=True)
    already_paid = attempt.status == "succeeded"
    # Заказ уже оплачен другой попыткой (старая ссылка Robokassa после смены цены
    # или второе окно оплаты): деньги пришли дважды, нужен возврат.
    paid_by_other = order.paid_at is not None and not already_paid
    if apply_payment(order, attempt, p, datetime.now(UTC)):
        log.error("payment amount mismatch attempt=%s", attempt.id)
        from app.infrastructure.alerts import client_email, safe_alert

        safe_alert(
            f"⚠️ Сумма оплаты не сошлась\nЗаказ {order.id}\n"
            f"Клиент: {client_email(order.user_id)}\nКод: amount_mismatch"
        )
    if receipts is not None and not already_paid and attempt.status == "succeeded":
        user = session.get_user(order.user_id) if order.user_id else None
        ensure_for_succeeded_payment(receipts, order, attempt, user.email if user else None)
    session.commit()
    if paid_by_other and attempt.status == "succeeded":
        from app.infrastructure.alerts import client_email, safe_alert

        log.error("double payment order=%s attempt=%s", order.id, attempt.id)
        safe_alert(
            f"⚠️ Заказ оплачен второй раз, нужен возврат\nЗаказ {order.id}\n"
            f"Сумма второй оплаты: {attempt.amount_kopecks / 100:.2f} ₽\n"
            f"Клиент: {client_email(order.user_id)}\nКод: double_payment",
            dedupe=f"double_payment:{attempt.id}",
        )
        return
    if not already_paid and attempt.status == "succeeded":
        from app.application.partners.service import alert_line as partner_alert_line
        from app.infrastructure.alerts import client_email, safe_alert

        safe_alert(
            paid_alert(order, attempt.amount_kopecks)
            + client_email(order.user_id)
            + partner_alert_line(order, attempt.amount_kopecks)
        )


def paid_alert(order: Order, kopecks: int) -> str:
    """Текст оплаты в Telegram без почты клиента; доплату видно сразу, с заказом разбора."""
    rub = kopecks / 100
    marker = colors_marker(order.recipe_snapshot)
    if marker:
        return (
            f"🎨 Доплата «Образ в других цветах», оплачено {rub:g} ₽\nЗаказ {order.id}\n"
            f"К разбору {marker.get('parent')}\nКлиент: "
        )
    return f"💰 Новый заказ, оплачено {rub:g} ₽\nЗаказ {order.id}\nКлиент: "


def _description(order: Order) -> str:
    # Не зависит от последующих правок названия шаблона: повтор POST идентичен.
    if colors_marker(order.recipe_snapshot):
        return f"MyFace Style: образ в других цветах, заказ {order.id}"
    return f"MyFace Style: разбор лица и стиля, заказ {order.id}"


def _return_url(order: Order) -> str:
    """После оплаты доплаты клиент возвращается в свой разбор, а не в пустой заказ."""
    marker = colors_marker(order.recipe_snapshot)
    parent = marker.get("parent") if marker else None
    try:
        return f"/orders/{uuid.UUID(str(parent))}" if parent else f"/orders/{order.id}"
    except ValueError:
        return f"/orders/{order.id}"


def _create_payment(
    provider: PaymentProvider,
    order: Order,
    attempt: PaymentAttempt,
    customer_email: str | None,
) -> ProviderPayment:
    return provider.create(
        idempotence_key=attempt.idempotence_key,
        amount_kopecks=attempt.amount_kopecks,
        description=_description(order),
        return_url=_return_url(order),
        customer_email=customer_email,
        attempt_id=str(attempt.id),
    )


def _push(
    session: Repository,
    provider: PaymentProvider,
    order: Order,
    attempt: PaymentAttempt,
    receipts: ReceiptsOutbox | None = None,
    reopen: Reopener | None = None,
) -> None:
    """Отправить попытку в платёжку. Повтор с тем же ключом не создаёт второй платёж."""
    created = (
        attempt.created_at.replace(tzinfo=UTC)
        if attempt.created_at.tzinfo is None
        else attempt.created_at
    )
    # платёжки гарантирует идемпотентность 24 часа. После 23 часов неизвестный
    # результат разбирается вручную; новый POST мог бы повторно списать деньги.
    if datetime.now(UTC) - created >= timedelta(hours=23):
        attempt.status = "needs_review"
        order.status = "needs_review"
        session.commit()
        raise PaymentUnavailableError("payment_requires_manual_review")
    user = session.get_user(order.user_id) if order.user_id else None
    email = user.email if user else None
    order_id, attempt_id = order.id, attempt.id
    if reopen is not None:
        session.commit()
        _close_repo_connection(session)
        try:
            p = _create_payment(provider, order, attempt, email)
        except ProviderError as e:
            with reopen() as later:
                later_order = later.get_order(order_id)
                later_attempt = later.get_paymentattempt(attempt_id)
                if later_order is not None and later_attempt is not None:
                    later_attempt.status = "unknown"
                    later.commit()
            raise PaymentUnavailableError from e
        if p.status == "succeeded":
            p = replace(p, status="pending")
        with reopen() as later:
            later_order = later.get_order(order_id)
            later_attempt = later.get_paymentattempt(attempt_id)
            if later_order is None or later_attempt is None:
                raise PaymentUnavailableError("payment_unavailable")
            _apply(later, later_order, later_attempt, p, receipts)
            order.status = later_order.status
            attempt.status = later_attempt.status
            attempt.provider_payment_id = later_attempt.provider_payment_id
            attempt.confirmation_url = later_attempt.confirmation_url
        return
    try:
        p = _create_payment(provider, order, attempt, email)
    except ProviderError as e:
        attempt.status = "unknown"
        session.commit()
        raise PaymentUnavailableError from e
    if p.status == "succeeded":
        # Успех оплаты проводит только уведомление: здесь лишь запоминаем платёж.
        p = replace(p, status="pending")
    _apply(session, order, attempt, p, receipts)


def _attempt_from_metadata(session: Repository, p: ProviderPayment) -> PaymentAttempt | None:
    try:
        attempt_id = uuid.UUID(p.attempt_id)
    except ValueError:
        return None
    attempt = session.get_paymentattempt(attempt_id)
    if attempt is None or attempt.provider_payment_id not in (None, p.id):
        return None
    return attempt


def confirm_from_provider(
    session: Repository,
    provider: PaymentProvider,
    payment_id: str,
    receipts: ReceiptsOutbox | None = None,
    reopen: Reopener | None = None,
) -> bool:
    """Применить уведомление о платеже: состояние читаем у провайдера, не из тела уведомления.

    False — платёж не наш (нет такой попытки), уведомление можно спокойно подтвердить.
    ProviderError пробрасывается: платёжки повторит уведомление, повтор безопасен.
    """

    def apply_observed(repo: Repository, observed: ProviderPayment) -> bool:
        found = repo.attempt_by_provider_payment_id(payment_id)
        if found is None:
            # Уведомление пришло раньше, чем сохранён ответ на создание платежа.
            found = _attempt_from_metadata(repo, observed)
        if found is None:
            return False
        order = repo.get_order(found.order_id)
        if order is None:
            return False
        _apply(repo, order, found, observed, receipts)
        return True

    if reopen is not None:
        session.commit()
        _close_repo_connection(session)
        observed = provider.get(payment_id)
        with reopen() as later:
            return apply_observed(later, observed)
    observed = provider.get(payment_id)
    return apply_observed(session, observed)


RECONCILE_MAX_AGE = timedelta(days=1)


def confirm_observed(
    session: Repository,
    observed: ProviderPayment,
    receipts: ReceiptsOutbox | None = None,
    reopen: Reopener | None = None,
) -> bool:
    """Применить уже проверенное уведомление (подпись ResultURL), без повторного GET.

    Нужен для тестового режима Robokassa, где OpStateExt недоступен.
    """

    def apply_observed(repo: Repository, payment: ProviderPayment) -> bool:
        found = repo.attempt_by_provider_payment_id(payment.id)
        if found is None:
            found = _attempt_from_metadata(repo, payment)
        if found is None:
            return False
        order = repo.get_order(found.order_id)
        if order is None:
            return False
        _apply(repo, order, found, payment, receipts)
        return True

    if reopen is not None:
        session.commit()
        _close_repo_connection(session)
        with reopen() as later:
            return apply_observed(later, observed)
    return apply_observed(session, observed)


def reconcile_pending(
    session: Repository,
    provider: PaymentProvider,
    receipts: ReceiptsOutbox | None = None,
    *,
    now: datetime | None = None,
) -> int:
    """Перечитать у платёжки ждущие платежи за последние сутки. Повтор безопасен."""
    since = (now or datetime.now(UTC)) - RECONCILE_MAX_AGE
    applied = 0
    for payment_id in session.pending_payment_ids(since):
        try:
            if confirm_from_provider(session, provider, payment_id, receipts):
                applied += 1
        except ProviderError:
            session.rollback()
            log.warning("payment_reconcile_unavailable", extra={"payment_id": payment_id})
    return applied


def _razbor_price(
    session: Repository, product: Product, promo_code: str | None
) -> tuple[int, str | None]:
    """Цена разбора: полная цена товара или цена активного промокода."""
    price = product.price_kopecks or 0
    if promo_code is None or not promo_code.strip():
        return price, None
    if product.slug != "razbor":
        raise RejectedError("promo_invalid")
    from app.application.promo.service import find_active

    db = getattr(session, "session", session)
    promo = find_active(db, promo_code)
    return promo.price_kopecks, promo.code


def _apply_unpaid_price(
    session: Repository, order: Order, price: int, promo_code: str | None
) -> None:
    """Повторное оформление того же фото может добавить или снять промокод до оплаты."""
    if order.product_slug != "razbor":
        return
    if order.amount_kopecks == price and order.promo_code == promo_code:
        return
    order.amount_kopecks = price
    order.promo_code = promo_code
    attempt = last_attempt(session, order)
    if attempt is not None and attempt.status in ("pending", "created", "unknown", "needs_review"):
        # Старая ссылка Robokassa остаётся на прежнюю сумму: новую попытку создадим отдельно.
        attempt.status = "canceled"
    session.flush()


def start_payment(
    session: Repository,
    provider: PaymentProvider,
    *,
    user_id: uuid.UUID,
    draft_hash: str,
    photo: Photo | None,
    product: Product,
    gift: tuple[str, str | None] | None = None,
    rendered: Rendered,
    bindings: list[tuple[str, uuid.UUID]],
    settings: AppConfig,
    receipts: ReceiptsOutbox | None = None,
    reopen: Reopener | None = None,
    promo_code: str | None = None,
) -> tuple[Order, PaymentAttempt | None]:
    """Создать заказ и платёж или вернуть уже начатые. Двойное нажатие не создаёт второй платёж."""
    locked = session.lock_photos([identifier for _, identifier in bindings])
    if len(locked) != len(bindings) or any(not is_ready(p.status) for p in locked.values()):
        raise RejectedError("photo_not_found")
    # Also serializes text-only requests; photos are always locked before the user/order.
    session.get_user(user_id, with_for_update=True, populate_existing=True)
    media_hash = fingerprint(bindings)
    recipe = GenerationRecipe.model_validate(product.generation_config)
    snapshot = {
        "slug": product.slug,
        "title": product.title,
        "fields": deepcopy(product.fields or []),
        "generation": recipe.model_dump(),
        "media_version": 1,
        "photos": [[key, str(identifier)] for key, identifier in bindings],
    }
    marker = razbor_marker(product.example_snapshot)
    if marker is not None:
        # Разбор готовит отдельный конвейер; его версия запечатывается в покупке.
        snapshot["razbor"] = deepcopy(marker)
    prompt = rendered.prompt
    inputs = [list(d) for d in rendered.details] if rendered.details else None
    order = session.matching_order(user_id, media_hash, product, prompt, gift is not None)
    if order is not None and gift and order.status == "awaiting_payment":
        # Повторное нажатие с исправленным текстом — обновляем открытку, платёж тот же.
        order.gift_from, order.gift_message = gift
    price, applied_promo = _razbor_price(session, product, promo_code)
    if order is None:
        order = Order(
            id=uuid.uuid4(),
            draft_token_hash=draft_hash,
            user_id=user_id,
            photo_id=bindings[0][1] if bindings else None,
            media_fingerprint=media_hash,
            product_id=product.id,
            product_title=product.title,
            product_slug=product.slug,
            duration_s=product.duration_s,
            prompt=prompt,
            recipe_snapshot=snapshot,
            inputs=inputs,
            amount_kopecks=price,
            currency="RUB",
            status="awaiting_payment",
            share_token=secrets.token_urlsafe(24),
            gift_from=gift[0] if gift else None,
            gift_message=gift[1] if gift else None,
            promo_code=applied_promo,
        )
        order = session.add_order(order)
        session.flush()
        for position, (key, identifier) in enumerate(bindings):
            session.add_orderphoto(
                OrderPhoto(order_id=order.id, position=position, field_key=key, photo_id=identifier)
            )
        session.flush()
    elif order.status == "awaiting_payment" and order.paid_at is None:
        _apply_unpaid_price(session, order, price, applied_promo)

    return ensure_payment(session, provider, order, receipts, reopen=reopen)


def start_free_razbor(
    session: Repository,
    *,
    draft_hash: str,
    user_id: uuid.UUID | None,
    product: Product,
    bindings: list[tuple[str, uuid.UUID]],
    marker: dict[str, object],
    rendered: Rendered | None = None,
) -> Order:
    """Пробный стенд: заказ разбора сразу оплачен, платёжки и чека нет. Деньги не берём."""
    locked = session.lock_photos([identifier for _, identifier in bindings])
    if len(locked) != len(bindings) or any(not is_ready(p.status) for p in locked.values()):
        raise RejectedError("photo_not_found")
    recipe = GenerationRecipe.model_validate(product.generation_config)
    snapshot: dict[str, object] = {
        "slug": product.slug,
        "title": product.title,
        "fields": deepcopy(product.fields or []),
        "generation": recipe.model_dump(),
        "media_version": 1,
        "photos": [[key, str(identifier)] for key, identifier in bindings],
        "razbor": deepcopy(marker),
        "free": True,
    }
    prompt = rendered.prompt if rendered is not None else ""
    inputs = (
        [list(d) for d in rendered.details] if rendered is not None and rendered.details else None
    )
    order = session.add_order(
        Order(
            id=uuid.uuid4(),
            draft_token_hash=draft_hash,
            user_id=user_id,
            photo_id=bindings[0][1] if bindings else None,
            media_fingerprint=fingerprint(bindings),
            product_id=product.id,
            product_title=product.title,
            product_slug=product.slug,
            duration_s=product.duration_s,
            prompt=prompt,
            recipe_snapshot=snapshot,
            inputs=inputs,
            amount_kopecks=0,
            currency="RUB",
            status="paid",
            paid_at=datetime.now(UTC),
            share_token=secrets.token_urlsafe(24),
        )
    )
    session.flush()
    for position, (key, identifier) in enumerate(bindings):
        session.add_orderphoto(
            OrderPhoto(order_id=order.id, position=position, field_key=key, photo_id=identifier)
        )
    session.commit()
    return order


def start_allowlisted_razbor(
    session: Repository,
    *,
    user_id: uuid.UUID,
    draft_hash: str,
    product: Product,
    bindings: list[tuple[str, uuid.UUID]],
    marker: dict[str, object],
    rendered: Rendered,
    gift: tuple[str, str | None] | None = None,
) -> Order:
    """Аккаунт из VG_FREE_EMAILS: разбор сразу оплачен за 0 ₽, без платёжки и чека.

    Повторное нажатие с тем же фото возвращает уже запущенный бесплатный разбор.
    """
    locked = session.lock_photos([identifier for _, identifier in bindings])
    if len(locked) != len(bindings) or any(not is_ready(p.status) for p in locked.values()):
        raise RejectedError("photo_not_found")
    session.get_user(user_id, with_for_update=True, populate_existing=True)
    media_hash = fingerprint(bindings)
    prompt = rendered.prompt
    existing = session.free_order(user_id, media_hash, product, prompt)
    if existing is not None:
        session.commit()
        return existing
    recipe = GenerationRecipe.model_validate(product.generation_config)
    snapshot: dict[str, object] = {
        "slug": product.slug,
        "title": product.title,
        "fields": deepcopy(product.fields or []),
        "generation": recipe.model_dump(),
        "media_version": 1,
        "photos": [[key, str(identifier)] for key, identifier in bindings],
        "razbor": deepcopy(marker),
        "free": True,
    }
    inputs = [list(d) for d in rendered.details] if rendered.details else None
    order = session.add_order(
        Order(
            id=uuid.uuid4(),
            draft_token_hash=draft_hash,
            user_id=user_id,
            photo_id=bindings[0][1] if bindings else None,
            media_fingerprint=media_hash,
            product_id=product.id,
            product_title=product.title,
            product_slug=product.slug,
            duration_s=product.duration_s,
            prompt=prompt,
            recipe_snapshot=snapshot,
            inputs=inputs,
            amount_kopecks=0,
            currency="RUB",
            status="paid",
            paid_at=datetime.now(UTC),
            share_token=secrets.token_urlsafe(24),
            gift_from=gift[0] if gift else None,
            gift_message=gift[1] if gift else None,
        )
    )
    session.flush()
    for position, (key, identifier) in enumerate(bindings):
        session.add_orderphoto(
            OrderPhoto(order_id=order.id, position=position, field_key=key, photo_id=identifier)
        )
    session.commit()
    return order


def make_free(session: Repository, order: Order) -> Order:
    """Неоплаченный разбор аккаунта из VG_FREE_EMAILS становится бесплатным и оплаченным."""
    session.get_order(order.id, with_for_update=True, populate_existing=True)
    if order.status != "awaiting_payment" or order.paid_at is not None:
        return order
    order.amount_kopecks = 0
    order.status = "paid"
    order.paid_at = datetime.now(UTC)
    order.recipe_snapshot = {**(order.recipe_snapshot or {}), "free": True}
    session.commit()
    return order


def ensure_payment(
    session: Repository,
    provider: PaymentProvider,
    order: Order,
    receipts: ReceiptsOutbox | None = None,
    reopen: Reopener | None = None,
) -> tuple[Order, PaymentAttempt | None]:
    """Возобновить оплату сохранённого заказа, не пересобирая его по новому шаблону.

    Вызывающий удерживает блокировку фото, затем здесь блокируется заказ — единый порядок.
    """
    session.get_order(order.id, with_for_update=True, populate_existing=True)
    if order.status != "awaiting_payment":
        return order, last_attempt(session, order)
    attempt = last_attempt(session, order)
    if attempt is not None and attempt.status in ("pending", "needs_review"):
        # Ждём уведомление платёжки: только оно меняет статус оплаты.
        session.commit()
        return order, attempt
    if attempt is None or attempt.status == "canceled":
        attempt = PaymentAttempt(
            id=uuid.uuid4(),
            order_id=order.id,
            provider=provider.name,
            sequence=attempt.sequence + 1 if attempt else 1,
            idempotence_key=secrets.token_hex(16),
            amount_kopecks=order.amount_kopecks,
            status="created",
        )
        attempt = session.add_paymentattempt(attempt)
    # Ключ и попытка сохранены до запроса: при обрыве повторим тем же ключом.
    session.commit()
    if attempt.status in ("created", "unknown"):
        _push(session, provider, order, attempt, receipts, reopen=reopen)
    return order, attempt
