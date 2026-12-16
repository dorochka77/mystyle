"""Сценарии заказа: оформить, показать владельцу, отдать ролик, открытка для получателя."""

import secrets
import uuid
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.config import AppConfig
from app.application.generation.catalog import ModelCatalog, selected_model
from app.application.generation.service import is_photo
from app.application.orders.payments import (
    PaymentUnavailableError,
    Reopener,
    ensure_payment,
    last_attempt,
    make_free,
    start_allowlisted_razbor,
    start_free_razbor,
    start_payment,
)
from app.application.orders.ports import Repository
from app.application.photos.attachments import owned_sources
from app.application.receipts.ports import ReceiptsOutbox
from app.domain.auth.codes import normalize_email
from app.domain.catalog.entities import Product
from app.domain.catalog.fields import render
from app.domain.catalog.media import ordered_photos
from app.domain.catalog.recipe import GenerationRecipe
from app.domain.errors import (
    ConflictError,
    LimitError,
    LoginRequiredError,
    NotFoundError,
    RejectedError,
    UnavailableError,
)
from app.domain.generation.entities import OrderVideo
from app.domain.orders.entities import SOURCE_ADMIN, Order
from app.domain.payments.entities import PaymentAttempt
from app.domain.payments.provider import PaymentProvider
from app.domain.photos.drafts import token_hash, valid_token
from app.domain.photos.status import is_ready
from app.domain.razbor.entities import (
    COLORS_AWAITING,
    COLORS_DONE,
    COLORS_FAILED,
    COLORS_KEY,
    COLORS_PRICE_KOPECKS,
    COLORS_SHADES,
    COLORS_SLUG,
    COLORS_TITLE,
    MAKEUP_MAP,
    PORTRAIT,
    REGEN_FREE,
    OrderReport,
    colors_marker,
    colors_variant,
    pdf_cache_name,
    razbor_marker,
)
from app.domain.retention.policy import razbor_deadline, video_deadline
from app.domain.statuses import ShareState


@dataclass(frozen=True)
class Viewer:
    """Кто смотрит: аккаунт, черновик браузера и/или персональная ссылка из письма."""

    user_id: uuid.UUID | None
    draft: str | None
    share: str | None = None


@dataclass(frozen=True)
class GiftText:
    sender: str
    message: str | None


@dataclass
class OrderView:
    order: Order
    attempt: PaymentAttempt | None
    video_ready: bool
    video_expires_at: datetime | None


def _generation(session: Repository, order: Order) -> OrderVideo | None:
    return session.generation_for_order(order.id)


def _view(session: Repository, order: Order, attempt: PaymentAttempt | None) -> OrderView:
    generation = _generation(session, order) if order.status == "fulfilled" else None
    expires_at = _deadline(order, generation) if generation is not None else None
    ready = bool(
        generation is not None
        and generation.video_s3_key
        and expires_at
        and datetime.now(UTC) < expires_at
    )
    return OrderView(order, attempt, ready, expires_at)


def _deadline(order: Order, generation: OrderVideo) -> datetime:
    return video_deadline(generation.finished_at, order.paid_at, order.created_at)


def _on_sale(session: Repository, slug: str) -> Product:
    product = session.sale_product(slug)
    if product is None:
        raise NotFoundError("product_not_found")
    return product


def _clean_gift(gift: GiftText | None) -> tuple[str, str | None] | None:
    if gift is None:
        return None
    sender = " ".join(gift.sender.split())
    if not sender:
        raise RejectedError("gift_sender_required")
    return sender, (gift.message or "").strip() or None


def _guest_buyer(
    session: Repository, email: str | None, privacy: bool, pd_consent: bool
) -> uuid.UUID:
    """Почта с шага оплаты: находим или создаём пользователя и записываем согласие."""
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.application.auth.service import DOCUMENTS
    from app.infrastructure.persistence.models import Consent, User

    if not privacy:
        raise RejectedError("privacy_required")
    if not pd_consent:
        raise RejectedError("consent_required")
    clean = normalize_email(email or "")
    if clean is None:
        raise RejectedError("email_invalid")
    db = getattr(session, "session", session)
    user = db.scalars(select(User).where(User.email == clean)).first()
    if user is None:
        user = User(id=uuid.uuid4(), email=clean)
        db.add(user)
        db.flush()
    now = datetime.now(UTC)
    for doc, version in DOCUMENTS.items():
        exists = db.scalars(
            select(Consent.id).where(
                Consent.user_id == user.id,
                Consent.document == doc,
                Consent.version == version,
            )
        ).first()
        if exists is None:
            db.add(
                Consent(
                    user_id=user.id,
                    document=doc,
                    version=version,
                    accepted_at=now,
                )
            )
    db.flush()
    return user.id


def place_order(
    session: Repository,
    provider: PaymentProvider,
    viewer: Viewer,
    *,
    product_slug: str,
    gift: GiftText | None,
    inputs: dict[str, str] | None = None,
    photo_inputs: dict[str, list[uuid.UUID]],
    model_catalog: ModelCatalog,
    settings: AppConfig,
    receipts: ReceiptsOutbox | None = None,
    reopen: Reopener | None = None,
    promo_code: str | None = None,
    email: str | None = None,
    privacy: bool = False,
    pd_consent: bool = False,
) -> OrderView:
    # Чек и ссылка на разбор уходят на почту. Код из письма больше не нужен:
    # почту можно указать прямо на шаге оплаты.
    user_id = viewer.user_id
    product = _on_sale(session, product_slug)
    marker = razbor_marker(product.example_snapshot)
    if settings.free_razbor and marker is not None:
        # Пробный стенд: без входа и оплаты, владелец заказа определяется по cookie черновика.
        bindings = ordered_photos(product.fields, photo_inputs)
        photos = owned_sources(session, bindings, draft=viewer.draft, user_id=user_id)
        rendered = render(product.prompt, product.fields, inputs or {})
        order = start_free_razbor(
            session,
            draft_hash=photos[0].draft_token_hash if photos else "authenticated",
            user_id=user_id,
            product=product,
            bindings=bindings,
            marker=marker,
            rendered=rendered,
        )
        return _view(session, order, None)
    guest = user_id is None
    if guest:
        if marker is None:
            raise LoginRequiredError("login_required")
        user_id = _guest_buyer(session, email, privacy, pd_consent)
    elif email:
        # Вошедший может указать другую почту для чека и разбора.
        typed = _guest_buyer(session, email, True, True)
        user_id = typed
    bindings = ordered_photos(product.fields, photo_inputs)
    # Бесплатно только для подтверждённого входа: почта, введённая на шаге оплаты,
    # не подтверждена, и по ней нельзя получить чужой бесплатный доступ.
    if marker is not None and not guest and _allowlisted(session, viewer.user_id, settings):
        # Аккаунт из списка бесплатных: разбор без оплаты.
        photos = owned_sources(
            session, bindings, draft=viewer.draft, user_id=None if guest else user_id
        )
        rendered = render(product.prompt, product.fields, inputs or {})
        order = start_allowlisted_razbor(
            session,
            user_id=user_id,
            draft_hash=photos[0].draft_token_hash if photos else "authenticated",
            product=product,
            bindings=bindings,
            marker=marker,
            rendered=rendered,
            gift=_clean_gift(gift),
        )
        return _view(session, order, None)
    # Гостевая почта не подтверждена, поэтому фото остаётся у браузера, а не у аккаунта.
    photos = owned_sources(
        session, bindings, draft=viewer.draft, user_id=None if guest else user_id
    )
    if razbor_marker(product.example_snapshot) is None:
        recipe = GenerationRecipe.model_validate(product.generation_config)
        selected_model(model_catalog, recipe.model).check(
            duration_s=product.duration_s,
            resolution=recipe.resolution,
            image_mode=recipe.image_mode,
            photo_count=len(bindings),
            reference_video=recipe.reference_video is not None,
            audio=recipe.audio,
        )
    # Промпт собираем и проверяем текст покупателя до платежа.
    rendered = render(product.prompt, product.fields, inputs or {})
    try:
        order, attempt = start_payment(
            session,
            provider,
            user_id=user_id,
            draft_hash=photos[0].draft_token_hash if photos else "authenticated",
            photo=photos[0] if photos else None,
            bindings=bindings,
            product=product,
            gift=_clean_gift(gift),
            rendered=rendered,
            settings=settings,
            receipts=receipts,
            promo_code=promo_code,
        )
    except PaymentUnavailableError as e:
        raise UnavailableError("payment_unavailable") from e
    return _view(session, order, attempt)


def _allowlisted(session: Repository, user_id: uuid.UUID, settings: AppConfig) -> bool:
    user = session.get_user(user_id)
    if user is None:
        return False
    if getattr(user, "free_access", False):
        return True
    if not settings.free_emails.strip():
        return False
    return settings.is_free_email(user.email)


def my_orders(
    session: Repository, user_id: uuid.UUID | None, limit: int, offset: int
) -> tuple[list[Order], int]:
    """«Мои видео»: страница заказов, новые сверху. Старые не отбрасываются."""
    if user_id is None:
        raise LoginRequiredError("login_required")
    return session.customer_orders(user_id, limit, offset)


def my_order_views(
    session: Repository, user_id: uuid.UUID | None, limit: int, offset: int
) -> tuple[list[OrderView], int]:
    """Страница «Мои видео» с готовностью ролика. Скачивание — на странице заказа."""
    orders, total = my_orders(session, user_id, limit, offset)
    return [_view(session, o, None) for o in orders], total


def _draft_matches(order: Order, draft: str | None) -> bool:
    return valid_token(draft) and secrets.compare_digest(
        order.draft_token_hash, token_hash(draft or "")
    )


def _buyer_owns(order: Order, viewer: Viewer) -> bool:
    """Покупатель: вошедший аккаунт или тот же браузер, который загрузил фото."""
    if viewer.user_id is not None and order.user_id == viewer.user_id:
        return True
    return _draft_matches(order, viewer.draft)


def _share_opens(order: Order, viewer: Viewer) -> bool:
    """Персональная ссылка открывает только уже оплаченный разбор."""
    if not viewer.share or order.paid_at is None:
        return False
    if order.status in ("awaiting_payment", "canceled") or order.source == SOURCE_ADMIN:
        return False
    return secrets.compare_digest(order.share_token, viewer.share)


def _owned_order(
    session: Repository, order_id: uuid.UUID, viewer: Viewer, *, shared: bool = False
) -> Order:
    order = session.get_order(order_id)
    # Чужой и несуществующий заказ неотличимы.
    if order is None or not (
        _buyer_owns(order, viewer) or (shared and _share_opens(order, viewer))
    ):
        raise NotFoundError("not_found")
    return order


def show_order(session: Repository, order_id: uuid.UUID, viewer: Viewer) -> OrderView:
    """Только чтение из БД: статус оплаты меняет уведомление Robokassa, не этот запрос."""
    order = _owned_order(session, order_id, viewer, shared=True)
    return _view(session, order, last_attempt(session, order))


def resume_order_payment(
    session: Repository,
    provider: PaymentProvider,
    order_id: uuid.UUID,
    viewer: Viewer,
    receipts: ReceiptsOutbox | None = None,
    reopen: Reopener | None = None,
    settings: AppConfig | None = None,
) -> OrderView:
    order = _owned_order(session, order_id, viewer)
    if order.user_id is None:
        raise LoginRequiredError("login_required")
    bindings = session.order_bindings(order)
    photos = session.lock_photos([identifier for _, identifier in bindings])
    if order.status == "awaiting_payment" and (
        len(photos) != len(bindings) or any(not is_ready(p.status) for p in photos.values())
    ):
        raise NotFoundError("photo_not_found")
    if (
        settings is not None
        and order.status == "awaiting_payment"
        and (
            razbor_marker(order.recipe_snapshot) is not None
            or colors_marker(order.recipe_snapshot) is not None
        )
        and viewer.user_id is not None
        and _allowlisted(session, viewer.user_id, settings)
    ):
        return _view(session, make_free(session, order), None)
    try:
        order, attempt = ensure_payment(session, provider, order, receipts, reopen=reopen)
    except PaymentUnavailableError as error:
        raise UnavailableError("payment_unavailable") from error
    session.commit()
    return _view(session, order, attempt)


@dataclass(frozen=True)
class VideoFile:
    key: str
    expires_at: datetime


def _video_file(session: Repository, order: Order) -> VideoFile:
    generation = _generation(session, order)
    if order.status != "fulfilled" or generation is None or not generation.video_s3_key:
        raise NotFoundError("not_found")
    deadline = _deadline(order, generation)
    if datetime.now(UTC) >= deadline:
        raise NotFoundError("not_found")
    return VideoFile(generation.video_s3_key, deadline)


def order_video(session: Repository, order_id: uuid.UUID, viewer: Viewer) -> VideoFile:
    """Готовый файл с датой окончания доступа, только владельцу заказа."""
    return _video_file(session, _owned_order(session, order_id, viewer))


@dataclass(frozen=True)
class RazborView:
    status: str
    step: str
    images_done: int
    images_total: int
    # Текст и картинки отдаём только после успеха: до этого клиент видит один прогресс.
    report: dict[str, object] | None
    image_variants: list[str]
    retake_reason: str | None
    failed: bool
    # Готовый разбор хранится RAZBOR_KEEP: потом файлы и текст удаляются.
    expires_at: datetime | None = None
    expired: bool = False
    # Кнопка «Перегенерировать образ»: сколько бесплатных осталось и что сейчас рисуется.
    regenerations_left: int = 0
    regenerating: tuple[str, ...] = ()
    # Версия каждой картинки (имя файла): после перерисовки ссылка меняется, кэш не мешает.
    image_versions: dict[str, str] | None = None
    # Доплата «Образ в других цветах»: купленные наборы, без служебных полей.
    color_sets: tuple[dict[str, object], ...] = ()
    colors_price_rub: int = COLORS_PRICE_KOPECKS // 100


def _public_sets(report: OrderReport) -> tuple[dict[str, object], ...]:
    out = []
    for entry in report.color_sets or []:
        looks = entry.get("looks")
        out.append(
            {
                "look": entry.get("look"),
                "status": entry.get("status"),
                "order_id": entry.get("order_id"),
                "looks": looks if isinstance(looks, list) else [],
            }
        )
    return tuple(out)


def _razbor_deadline(report: OrderReport) -> datetime | None:
    if report.status not in ("succeeded", "failed"):
        return None
    return razbor_deadline(report.finished_at, report.created_at)


def _razbor_expired(report: OrderReport) -> bool:
    deadline = _razbor_deadline(report)
    return report.purged_at is not None or (deadline is not None and datetime.now(UTC) >= deadline)


def order_razbor(session: Repository, order_id: uuid.UUID, viewer: Viewer) -> RazborView:
    """Ход и итог разбора, только владельцу уже оплаченного заказа."""
    order = _owned_order(session, order_id, viewer, shared=True)
    report = session.report_for_order(order.id) if order.paid_at is not None else None
    if report is None:
        raise NotFoundError("not_found")
    expired = _razbor_expired(report)
    done = report.status == "succeeded" and not expired
    error = report.error or ""
    return RazborView(
        status=report.status,
        step=report.step,
        images_done=report.images_done,
        images_total=report.images_total,
        report=report.report if done else None,
        image_variants=[] if expired else sorted((report.image_keys or {}).keys()),
        retake_reason=error.removeprefix("retake:") if error.startswith("retake:") else None,
        failed=report.status == "failed",
        expires_at=_razbor_deadline(report),
        expired=expired,
        regenerations_left=_regenerations_left(report) if done else 0,
        regenerating=tuple(report.regen_queue or ()) if done else (),
        image_versions=_image_versions(report) if done else None,
        color_sets=_public_sets(report) if done else (),
    )


def _regenerations_left(report: OrderReport) -> int:
    return max(0, REGEN_FREE - report.regenerations_used)


def _image_versions(report: OrderReport) -> dict[str, str]:
    return {
        variant: key.rsplit("/", 1)[-1].removesuffix(".jpg")
        for variant, key in (report.image_keys or {}).items()
    }


def request_regeneration(
    session: Repository, order_id: uuid.UUID, variant: str, viewer: Viewer
) -> tuple[uuid.UUID, int]:
    """Ставит одну картинку на перерисовку и списывает бесплатную попытку.

    Строка отчёта блокируется: два быстрых нажатия не потратят лишнюю попытку и не
    обойдут лимит. Возвращает id отчёта для очереди и сколько попыток осталось.
    """
    order = _owned_order(session, order_id, viewer)
    report = (
        session.report_for_order(order.id, with_for_update=True)
        if order.paid_at is not None
        else None
    )
    if (
        report is None
        or report.status != "succeeded"
        or _razbor_expired(report)
        or variant in (PORTRAIT, MAKEUP_MAP)
        or variant not in (report.image_keys or {})
    ):
        raise NotFoundError("not_found")
    queue = list(report.regen_queue or [])
    if variant in queue:
        raise ConflictError("regen_running")
    if _regenerations_left(report) <= 0:
        raise LimitError("regen_limit")
    report.regen_queue = [*queue, variant]
    report.regenerations_used += 1
    session.commit()
    return report.id, _regenerations_left(report)


# По готовому отчёту и ключу образа: до n замен {"shade": ..., "technique": ...}.
ShadePicker = Callable[[dict[str, object], str, int], list[dict[str, object]]]


def request_colors(
    session: Repository,
    provider: PaymentProvider,
    order_id: uuid.UUID,
    look: str,
    viewer: Viewer,
    pick: ShadePicker,
    receipts: ReceiptsOutbox | None = None,
    reopen: Reopener | None = None,
    settings: AppConfig | None = None,
) -> OrderView:
    """Доплата «Образ в других цветах»: отдельный заказ на 99 ₽ к готовому разбору.

    Клиент выбирает одну стрижку из своих образов; оттенки подбираются сразу и
    запечатываются в наборе, чтобы оплаченное совпало с нарисованным. Повторное нажатие
    по неоплаченному набору возобновляет ту же оплату, оплаченный второй раз не продаём.
    """
    parent = _owned_order(session, order_id, viewer)
    if parent.user_id is None:
        raise LoginRequiredError("login_required")
    report = (
        session.report_for_order(parent.id, with_for_update=True)
        if parent.paid_at is not None
        else None
    )
    if (
        report is None
        or report.status != "succeeded"
        or _razbor_expired(report)
        or not isinstance(report.report, dict)
        or look not in (report.image_keys or {})
        or _look(report.report, look) is None
    ):
        raise NotFoundError("not_found")
    sets = [dict(e) for e in report.color_sets or []]
    entry = next((e for e in sets if e.get("look") == look), None)
    if entry is not None and entry.get("status") != COLORS_FAILED:
        child = session.get_order(uuid.UUID(str(entry["order_id"])))
        if entry.get("status") != COLORS_AWAITING or child is None:
            raise ConflictError("colors_bought")
        if child.status != "awaiting_payment":
            # Оплата уже прошла, набор встанет в очередь вместе с заказом.
            session.commit()
            return _view(session, child, None)
        if _colors_free(session, viewer.user_id, settings):
            return _view(session, make_free(session, child), None)
        return _pay(session, provider, child, receipts, reopen)
    base = _look(report.report, look)
    assert base is not None
    shades = pick(report.report, look, COLORS_SHADES)
    if not shades:
        raise NotFoundError("no_shades")
    child = session.add_order(
        Order(
            id=uuid.uuid4(),
            draft_token_hash=parent.draft_token_hash,
            user_id=parent.user_id,
            product_title=COLORS_TITLE,
            product_slug=COLORS_SLUG,
            duration_s=0,
            prompt="",
            recipe_snapshot={COLORS_KEY: {"parent": str(parent.id), "look": look}},
            amount_kopecks=COLORS_PRICE_KOPECKS,
            currency="RUB",
            status="awaiting_payment",
            share_token=secrets.token_urlsafe(24),
        )
    )
    session.flush()
    fresh: dict[str, object] = {
        "look": look,
        "order_id": str(child.id),
        "status": COLORS_AWAITING,
        "looks": [
            {**deepcopy(base), **option, "key": colors_variant(look, i)}
            for i, option in enumerate(shades)
        ],
    }
    report.color_sets = [e for e in sets if e.get("look") != look] + [fresh]
    session.flush()
    if _colors_free(session, viewer.user_id, settings):
        return _view(session, make_free(session, child), None)
    return _pay(session, provider, child, receipts, reopen)


def _colors_free(
    session: Repository, user_id: uuid.UUID | None, settings: AppConfig | None
) -> bool:
    """Доплата «Образ в других цветах» бесплатна для аккаунтов из VG_FREE_EMAILS.

    Смотрим только на подтверждённый вход, а не на почту заказа: гость мог ввести любую.
    """
    return settings is not None and user_id is not None and _allowlisted(session, user_id, settings)


def _pay(
    session: Repository,
    provider: PaymentProvider,
    order: Order,
    receipts: ReceiptsOutbox | None,
    reopen: Reopener | None,
) -> OrderView:
    try:
        order, attempt = ensure_payment(session, provider, order, receipts, reopen=reopen)
    except PaymentUnavailableError as error:
        raise UnavailableError("payment_unavailable") from error
    session.commit()
    return _view(session, order, attempt)


def _look(report: dict[str, object], key: str) -> dict[str, object] | None:
    looks = report.get("looks")
    for item in looks if isinstance(looks, list) else []:
        if isinstance(item, dict) and item.get("key") == key:
            return item
    return None


def colors_parent(order: Order) -> uuid.UUID | None:
    """Куда вернуть клиента после оплаты доплаты: в его разбор."""
    marker = colors_marker(order.recipe_snapshot)
    try:
        return uuid.UUID(str(marker["parent"])) if marker else None
    except (KeyError, ValueError):
        return None


def razbor_image_key(session: Repository, order_id: uuid.UUID, variant: str, viewer: Viewer) -> str:
    order = _owned_order(session, order_id, viewer, shared=True)
    report = session.report_for_order(order.id) if order.paid_at is not None else None
    key = (report.image_keys or {}).get(variant) if report is not None else None
    if variant == PORTRAIT and report is not None:
        # Фото «сейчас»: копия лица, которую разбор сохранил рядом с образами.
        key = f"orders/{order.id}/razbor/{PORTRAIT}.jpg"
    if key is None or report is None or _razbor_expired(report):
        raise NotFoundError("not_found")
    return key


@dataclass(frozen=True)
class RazborPdfSource:
    report: dict[str, object]
    # Копия лица из разбора; у разборов до копии — исходник, если он ещё не удалён.
    photo_keys: list[str]
    image_keys: dict[str, str]
    # Имя кэша PDF: меняется, когда дорисован набор оттенков.
    cache_name: str


def razbor_pdf_source(session: Repository, order_id: uuid.UUID, viewer: Viewer) -> RazborPdfSource:
    """Всё, из чего собирается PDF готового разбора, только владельцу."""
    order = _owned_order(session, order_id, viewer, shared=True)
    report = session.report_for_order(order.id) if order.paid_at is not None else None
    if (
        report is None
        or report.status != "succeeded"
        or not report.report
        or _razbor_expired(report)
    ):
        raise NotFoundError("not_found")
    keys = [f"orders/{order.id}/razbor/{PORTRAIT}.jpg"]
    bindings = session.order_bindings(order)
    photo = session.lock_photos([bindings[0][1]]).get(bindings[0][1]) if bindings else None
    if photo is not None and photo.s3_key is not None and photo.status != "purged":
        keys.append(photo.s3_key)
    done = [
        e for e in report.color_sets or [] if isinstance(e, dict) and e.get("status") == COLORS_DONE
    ]
    data = {**report.report, "color_sets": done} if done else report.report
    return RazborPdfSource(
        data, keys, dict(report.image_keys or {}), pdf_cache_name(report.color_sets)
    )


def _shared_order(session: Repository, token: str) -> Order:
    if not (16 <= len(token) <= 64):
        raise NotFoundError("not_found")
    order = session.shared_order(token)
    # До оплаты публичной страницы заказа не существует.
    if (
        order is None
        or order.paid_at is None
        or order.status in ("awaiting_payment", "canceled")
        or order.source == SOURCE_ADMIN
    ):
        raise NotFoundError("not_found")
    return order


@dataclass(frozen=True)
class SharedVideoView:
    sender: str | None
    message: str | None
    product_title: str
    # preparing — ещё не готов, ready — можно смотреть, expired — срок хранения истёк.
    state: ShareState
    video_expires_at: datetime | None
    # Видео всё ещё продаётся — получателю ссылка «Сделать такое же со своим лицом».
    product_slug: str | None = None
    kind: str = "video"


def show_shared_video(session: Repository, token: str) -> SharedVideoView:
    """Ролик для получателя: без входа, по секретной ссылке."""
    order = _shared_order(session, token)
    g = _generation(session, order)
    state: ShareState
    if order.status == "fulfilled":
        state = (
            ShareState.ready
            if g is not None and g.video_s3_key and datetime.now(UTC) < _deadline(order, g)
            else ShareState.expired
        )
    elif order.status in ("failed", "refunding", "refunded"):
        state = ShareState.unavailable
    else:
        state = ShareState.preparing
    return SharedVideoView(
        order.gift_from,
        order.gift_message,
        order.product_title,
        state,
        _deadline(order, g) if order.status == "fulfilled" and g is not None else None,
        order.product_slug if session.sale_product(order.product_slug) is not None else None,
        "photo" if is_photo(order.recipe_snapshot) else "video",
    )


def shared_video_file(session: Repository, token: str) -> VideoFile:
    return _video_file(session, _shared_order(session, token))
