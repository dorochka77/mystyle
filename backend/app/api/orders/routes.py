"""Заказ и оплата для владельца черновика."""

import logging
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Cookie,
    Depends,
    Path,
    Query,
    Request,
    Response,
    status,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.auth.deps import UserId
from app.api.deps import (
    ModelsDep,
    RazborPdfRenderer,
    SettingsDep,
    StyleGuide,
    get_color_picker,
    get_orders_reopener,
    get_paid_kick,
    get_payment_provider,
    get_razbor_pdf,
    get_receipts,
    get_regen_dispatch,
    get_storage,
    get_style_guide,
)
from app.api.deps import OrdersDB as DB
from app.api.limits import ORDER_CREATE, LimiterDep
from app.api.photos.media import redirect_to
from app.api.photos.routes import DraftCookie
from app.application.config import AppConfig
from app.application.funnel import service as funnel
from app.application.generation.service import is_photo
from app.application.orders.payments import Reopener
from app.application.orders.service import (
    GiftText,
    OrderView,
    ShadePicker,
    Viewer,
    colors_parent,
    my_order_views,
    order_razbor,
    order_video,
    place_order,
    razbor_image_key,
    razbor_pdf_source,
    request_colors,
    request_regeneration,
    resume_order_payment,
    shared_video_file,
    show_order,
    show_shared_video,
)
from app.application.partners import service as partners
from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.application.receipts.ports import ReceiptsOutbox
from app.domain.catalog.fields import MAX_FIELDS, InputValues
from app.domain.catalog.media import PhotoInputs
from app.domain.errors import LimitError, NotFoundError
from app.domain.orders.entities import Order
from app.domain.payments.entities import PaymentAttempt
from app.domain.payments.provider import PaymentProvider
from app.domain.razbor.entities import PAUSED, RAZBOR_SLUG
from app.domain.retention.policy import aware
from app.domain.statuses import OrderStatus, PaymentAttemptStatus, ShareState
from app.infrastructure.persistence.deps import get_session

SHARE_COOKIE = "vg_share"
ShareCookie = Annotated[str | None, Cookie(alias=SHARE_COOKIE)]
VisitorCookie = Annotated[str | None, Cookie(alias=funnel.VISITOR_COOKIE)]

log = logging.getLogger(__name__)
router = APIRouter(tags=["orders"])


Provider = Annotated[PaymentProvider, Depends(get_payment_provider)]
Reopen = Annotated[Reopener | None, Depends(get_orders_reopener)]
Storage = Annotated[ObjectStorage, Depends(get_storage)]
Receipts = Annotated[ReceiptsOutbox, Depends(get_receipts)]
Kick = Annotated[Callable[[], None] | None, Depends(get_paid_kick)]
RefCookie = Annotated[str | None, Cookie(alias=partners.REF_COOKIE)]
PartnerDB = Annotated[Session, Depends(get_session)]


def _kick(kick: Callable[[], None]) -> None:
    try:
        kick()
    except Exception:
        log.warning("paid kick failed", exc_info=True)


def _attribute_partner(session: Session, order_id: uuid.UUID, ref: str | None) -> None:
    """Привязка к блогеру не должна ломать оформление заказа."""
    if ref is None:
        return
    try:
        partners.attribute_order(session, order_id, ref)
    except Exception:
        session.rollback()
        log.warning("partner attribution failed order=%s", order_id, exc_info=True)


class GiftIn(BaseModel):
    sender: str = Field(min_length=1, max_length=60)
    message: str | None = Field(default=None, max_length=200)


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    photo_inputs: PhotoInputs = Field(default_factory=dict, max_length=MAX_FIELDS)
    product_slug: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    gift: GiftIn | None = None
    # Динамические переменные выбранного шаблона; имена и ограничения задаёт сервер.
    inputs: InputValues = Field(default_factory=dict, max_length=MAX_FIELDS)
    # Промокод разбора. Пусто — полная цена. Неверный или выключенный код отклоняет заказ.
    promo_code: str | None = Field(default=None, max_length=32)
    # Почта для чека и разбора. Код из письма не нужен.
    email: str | None = Field(default=None, max_length=254)
    privacy: bool = False
    pd_consent: bool = False


class PaymentOut(BaseModel):
    status: PaymentAttemptStatus
    confirmation_url: str | None


class OrderOut(BaseModel):
    id: uuid.UUID
    status: OrderStatus
    product_slug: str
    product_title: str
    duration_s: int
    amount_rub: int
    photo_id: uuid.UUID | None
    payment: PaymentOut | None
    test_mode: bool
    video_ready: bool = False
    share_url: str
    video_expires_at: datetime | None = None
    gift_from: str | None = None
    gift_message: str | None = None
    details: list[tuple[str, str]] = []
    kind: Literal["video", "photo"] = "video"
    # Доплата «образ в других цветах» живёт внутри разбора: страница ведёт туда.
    parent_order_id: uuid.UUID | None = None

    @classmethod
    def of(cls, o: Order, a: PaymentAttempt | None, test_mode: bool) -> "OrderOut":
        payment = None
        if a is not None:
            url = a.confirmation_url if a.status == "pending" else None
            payment = PaymentOut(status=PaymentAttemptStatus(a.status), confirmation_url=url)
        return cls(
            id=o.id,
            status=OrderStatus(o.status),
            product_slug=o.product_slug,
            product_title=o.product_title,
            duration_s=o.duration_s,
            amount_rub=o.amount_kopecks // 100,
            share_url=f"/g/{o.share_token}",
            gift_from=o.gift_from,
            gift_message=o.gift_message,
            details=[(label, value) for label, value in o.inputs or []],
            photo_id=o.photo_id,
            payment=payment,
            test_mode=test_mode,
            kind="photo" if is_photo(o.recipe_snapshot) else "video",
            parent_order_id=colors_parent(o),
        )


def _out(v: OrderView, settings: AppConfig) -> OrderOut:
    out = OrderOut.of(v.order, v.attempt, test_mode=settings.robokassa_test_mode)
    out.video_ready = v.video_ready
    out.video_expires_at = v.video_expires_at
    return out


# Оформить и оплатить заказ можно только после входа: анонимный запрос получит 401.
BUYER_ONLY = {"x-roles": ["buyer"]}


@router.post(
    "/orders",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(ORDER_CREATE)],
    openapi_extra=BUYER_ONLY,
)
def create_order(
    settings: SettingsDep,
    models: ModelsDep,
    body: OrderIn,
    session: DB,
    provider: Provider,
    receipts: Receipts,
    user_id: UserId,
    limiter: LimiterDep,
    background: BackgroundTasks,
    partner_db: PartnerDB,
    reopen: Reopen = None,
    draft: DraftCookie = None,
    share: ShareCookie = None,
    kick: Kick = None,
    ref: RefCookie = None,
    visitor: VisitorCookie = None,
) -> OrderOut:
    # Пробный стенд платит за каждый запуск сам: суточный потолок на весь сайт.
    # Считаем только созданные заказы: неудачная попытка квоту не тратит.
    free = settings.free_razbor and body.product_slug == RAZBOR_SLUG
    if free and limiter.count("free_razbor:86400", 86400) >= settings.free_razbor_per_day:
        raise LimitError("free_razbor_daily_limit")
    gift = GiftText(body.gift.sender, body.gift.message) if body.gift else None
    view = place_order(
        session,
        provider,
        Viewer(user_id, draft, share),
        photo_inputs=body.photo_inputs,
        product_slug=body.product_slug,
        gift=gift,
        inputs=body.inputs,
        model_catalog=models,
        settings=settings,
        receipts=receipts,
        reopen=reopen,
        promo_code=body.promo_code,
        email=body.email,
        privacy=body.privacy,
        pd_consent=body.pd_consent,
    )
    if free:
        limiter.hit("free_razbor:86400", 86400)
    _attribute_partner(partner_db, view.order.id, ref)
    # Бесплатный разбор из списка почт оплачен сразу: запускаем его, не дожидаясь планировщика.
    if kick is not None and view.order.status == "paid" and view.attempt is None:
        background.add_task(_kick, kick)
    out = _out(view, settings)
    funnel.record_from_cookie(partner_db, visitor, funnel.ORDER_CREATED)
    if out.payment and out.payment.confirmation_url:
        funnel.record_from_cookie(partner_db, visitor, funnel.PAYMENT_URL_ISSUED)
    return out


class OrderListItem(BaseModel):
    id: uuid.UUID
    status: OrderStatus
    product_title: str
    duration_s: int
    amount_rub: int
    created_at: datetime
    video_ready: bool = False
    video_expires_at: datetime | None = None
    share_url: str
    parent_order_id: uuid.UUID | None = None


class OrderPage(BaseModel):
    items: list[OrderListItem]
    total: int
    limit: int
    offset: int


@router.get("/orders")
def list_orders(
    session: DB,
    user_id: UserId,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> OrderPage:
    """Заказы в кабинете, новые сверху. Страница, чтобы старые заказы не пропадали."""
    views, total = my_order_views(session, user_id, limit, offset)
    return OrderPage(
        items=[
            OrderListItem(
                id=v.order.id,
                status=OrderStatus(v.order.status),
                product_title=v.order.product_title,
                duration_s=v.order.duration_s,
                amount_rub=v.order.amount_kopecks // 100,
                created_at=aware(v.order.created_at),
                video_ready=v.video_ready,
                video_expires_at=v.video_expires_at,
                share_url=f"/g/{v.order.share_token}",
                parent_order_id=colors_parent(v.order),
            )
            for v in views
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/orders/{order_id}")
def get_order(
    order_id: uuid.UUID,
    session: DB,
    settings: SettingsDep,
    user_id: UserId,
    draft: DraftCookie = None,
    share: ShareCookie = None,
) -> OrderOut:
    """Только чтение из БД. Статус оплаты обновляется уведомлением Robokassa."""
    return _out(show_order(session, order_id, Viewer(user_id, draft, share)), settings)


@router.post(
    "/orders/{order_id}/payment", dependencies=[Depends(ORDER_CREATE)], openapi_extra=BUYER_ONLY
)
def resume_payment(
    order_id: uuid.UUID,
    session: DB,
    settings: SettingsDep,
    provider: Provider,
    receipts: Receipts,
    user_id: UserId,
    background: BackgroundTasks,
    reopen: Reopen = None,
    draft: DraftCookie = None,
    share: ShareCookie = None,
    kick: Kick = None,
) -> OrderOut:
    view = resume_order_payment(
        session,
        provider,
        order_id,
        Viewer(user_id, draft, share),
        receipts,
        reopen=reopen,
        settings=settings,
    )
    if kick is not None and view.order.status == "paid" and view.attempt is None:
        background.add_task(_kick, kick)
    return _out(view, settings)


@router.get("/orders/{order_id}/video")
def get_order_video(
    order_id: uuid.UUID,
    session: DB,
    storage: Storage,
    user_id: UserId,
    draft: DraftCookie = None,
    share: ShareCookie = None,
    download: bool = False,
) -> Response:
    """Готовый ролик только владельцу заказа: редирект на подписанную ссылку S3."""
    video = order_video(session, order_id, Viewer(user_id, draft, share))
    return redirect_to(
        storage,
        video.key,
        f"videograph-{order_id}.{video.key.rsplit('.', 1)[-1]}" if download else None,
        expires_at=video.expires_at,
    )


class SharedVideoOut(BaseModel):
    sender: str | None
    message: str | None
    product_title: str
    # preparing — ещё не готов, ready — можно смотреть, expired — срок хранения истёк,
    # unavailable — видео не будет.
    state: ShareState
    video_expires_at: datetime | None
    product_slug: str | None = None
    kind: Literal["video", "photo"] = "video"


@router.get("/share/{token}/order")
def open_shared_order(
    token: str,
    request: Request,
    response: Response,
    session: DB,
    settings: SettingsDep,
) -> OrderOut:
    """Персональная ссылка из письма: открывает оплаченный разбор без входа."""
    from app.application.orders.payments import last_attempt
    from app.application.orders.service import _shared_order, _view

    order = _shared_order(session, token)
    from app.domain.razbor.entities import razbor_marker

    if razbor_marker(order.recipe_snapshot) is None:
        raise NotFoundError("not_found")
    response.set_cookie(
        SHARE_COOKIE,
        token,
        max_age=30 * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return _out(_view(session, order, last_attempt(session, order)), settings)


@router.get("/share/{token}")
def get_shared_video(token: str, session: DB, response: Response) -> SharedVideoOut:
    """Страница получателя без входа, по секретной ссылке."""
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    video = show_shared_video(session, token)
    return SharedVideoOut(
        sender=video.sender,
        message=video.message,
        product_title=video.product_title,
        state=video.state,
        video_expires_at=video.video_expires_at,
        product_slug=video.product_slug,
        kind="photo" if video.kind == "photo" else "video",
    )


@router.get("/share/{token}/video")
def get_shared_video_file(
    token: str, session: DB, storage: Storage, download: bool = False
) -> Response:
    video = shared_video_file(session, token)
    return redirect_to(
        storage,
        video.key,
        f"videograph.{video.key.rsplit('.', 1)[-1]}" if download else None,
        expires_at=video.expires_at,
    )


class ColorSetOut(BaseModel):
    look: str
    status: Literal["awaiting_payment", "queued", "running", "done", "failed"]
    order_id: uuid.UUID
    looks: list[dict[str, object]]


class ColorsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    look: str = Field(pattern=r"^[a-z0-9_-]{1,64}$")


class RazborOut(BaseModel):
    status: Literal["queued", "running", "succeeded", "failed"]
    step: Literal["check", "analysis", "draw", "done"]
    images_done: int
    images_total: int
    report: dict[str, object] | None = None
    image_variants: list[str]
    # Если фото не подошло: причина, по которой клиент переснимает (too_dark, no_face и т. п.).
    retake_reason: str | None = None
    # Когда готовый разбор удалится; после этого expired и пустые картинки.
    expires_at: datetime | None = None
    expired: bool = False
    # Бесплатные перерисовки картинок: остаток, что рисуется сейчас, версии файлов.
    regenerations_left: int = 0
    regenerating: list[str] = []
    image_versions: dict[str, str] = {}
    # Доплата «Образ в других цветах»: цена и купленные наборы с их образами.
    colors_price_rub: int = 0
    color_sets: list[ColorSetOut] = []


class RegenerateOut(BaseModel):
    regenerations_left: int


@router.get("/orders/{order_id}/razbor")
def get_order_razbor(
    order_id: uuid.UUID,
    session: DB,
    user_id: UserId,
    style: Annotated[StyleGuide, Depends(get_style_guide)],
    draft: DraftCookie = None,
    share: ShareCookie = None,
) -> RazborOut:
    """Ход разбора для экрана ожидания. Текст разбора приходит только когда он готов."""
    view = order_razbor(session, order_id, Viewer(user_id, draft, share))
    return RazborOut(
        # Пауза ставится вручную; клиенту это просто «в очереди».
        status="queued" if view.status == PAUSED else view.status,  # type: ignore[arg-type]
        step=view.step,  # type: ignore[arg-type]
        images_done=view.images_done,
        images_total=view.images_total,
        report=style(view.report) if view.report else None,
        image_variants=view.image_variants,
        retake_reason=view.retake_reason,
        expires_at=view.expires_at,
        expired=view.expired,
        regenerations_left=view.regenerations_left,
        regenerating=list(view.regenerating),
        image_versions=view.image_versions or {},
        colors_price_rub=view.colors_price_rub,
        color_sets=[ColorSetOut.model_validate(e) for e in view.color_sets],
    )


@router.post(
    "/orders/{order_id}/razbor/colors",
    dependencies=[Depends(ORDER_CREATE)],
    openapi_extra=BUYER_ONLY,
)
def buy_razbor_colors(
    order_id: uuid.UUID,
    body: ColorsIn,
    session: DB,
    settings: SettingsDep,
    provider: Provider,
    receipts: Receipts,
    user_id: UserId,
    pick: Annotated[ShadePicker, Depends(get_color_picker)],
    background: BackgroundTasks,
    reopen: Reopen = None,
    kick: Kick = None,
    draft: DraftCookie = None,
    share: ShareCookie = None,
) -> OrderOut:
    """Доплата 99 ₽ «Образ в других цветах»: стрижка из разбора в четырёх других оттенках.

    Создаёт отдельный заказ и платёж; после оплаты клиент возвращается в свой разбор.
    """
    view = request_colors(
        session,
        provider,
        order_id,
        body.look,
        Viewer(user_id, draft, share),
        pick,
        receipts,
        reopen=reopen,
        settings=settings,
    )
    if kick is not None and view.order.status == "paid" and view.attempt is None:
        background.add_task(_kick, kick)
    return _out(view, settings)


@router.post("/orders/{order_id}/razbor/images/{variant}/regenerate", status_code=202)
def regenerate_order_razbor_image(
    order_id: uuid.UUID,
    variant: Annotated[str, Path(pattern=r"^[a-z0-9_-]{1,64}$")],
    session: DB,
    user_id: UserId,
    dispatch: Annotated[Callable[[uuid.UUID], None] | None, Depends(get_regen_dispatch)],
    draft: DraftCookie = None,
    share: ShareCookie = None,
) -> RegenerateOut:
    """«Перегенерировать образ»: новый образ: другая стрижка и оттенок. Бесплатно три раза."""
    report_id, left = request_regeneration(
        session, order_id, variant, Viewer(user_id, draft, share)
    )
    if dispatch is not None:
        try:
            dispatch(report_id)
        except Exception:
            # Очередь недоступна: перерисовку через 15 секунд подхватит планировщик.
            log.warning("razbor regen dispatch failed report=%s", report_id, exc_info=True)
    return RegenerateOut(regenerations_left=left)


@router.get("/orders/{order_id}/razbor/images/{variant}")
def get_order_razbor_image(
    order_id: uuid.UUID,
    variant: Annotated[str, Path(pattern=r"^[a-z0-9_-]{1,64}$")],
    session: DB,
    storage: Storage,
    user_id: UserId,
    draft: DraftCookie = None,
    share: ShareCookie = None,
) -> Response:
    """Картинка разбора владельцу: редирект на подписанную ссылку S3."""
    key = razbor_image_key(session, order_id, variant, Viewer(user_id, draft, share))
    return redirect_to(storage, key)


def _first_object(storage: ObjectStorage, keys: list[str]) -> bytes:
    for key in keys[:-1]:
        try:
            return storage.get(key)
        except ObjectNotFoundError:
            continue
    try:
        return storage.get(keys[-1])
    except ObjectNotFoundError as e:
        raise NotFoundError("not_found") from e


@router.get("/orders/{order_id}/razbor/pdf")
def get_order_razbor_pdf(
    order_id: uuid.UUID,
    session: DB,
    storage: Storage,
    render_pdf: Annotated[RazborPdfRenderer, Depends(get_razbor_pdf)],
    style: Annotated[StyleGuide, Depends(get_style_guide)],
    user_id: UserId,
    funnel_db: PartnerDB,
    draft: DraftCookie = None,
    share: ShareCookie = None,
    visitor: VisitorCookie = None,
) -> Response:
    """PDF готового разбора на A4: собирается на сервере и кладётся в S3 про запас."""
    src = razbor_pdf_source(session, order_id, Viewer(user_id, draft, share))
    cache_key = f"orders/{order_id}/razbor/{src.cache_name}"
    try:
        pdf = storage.get(cache_key)
    except ObjectNotFoundError:
        images = {name: storage.get(key) for name, key in src.image_keys.items()}
        pdf = render_pdf(style(src.report), _first_object(storage, src.photo_keys), images)
        storage.put(cache_key, pdf, "application/pdf")
    funnel.record_from_cookie(funnel_db, visitor, funnel.PDF_DOWNLOADED)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="myfacestyle-razbor.pdf"',
            # PDF меняется после перерисовки и доплаты, браузер не должен держать старый.
            "Cache-Control": "no-store",
        },
    )
