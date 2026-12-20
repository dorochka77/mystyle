"""Админка: Студия (черновики и генерации), готовые шаблоны, отчёты, платежи, история генераций.

Вход по логину и паролю из VG_ADMIN_LOGIN / VG_ADMIN_PASSWORD, отдельная cookie vg_admin.
Без входа — 401, кроме самого входа.
"""

import hashlib
import logging
import secrets
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    File,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.auth.deps import ADMIN_COOKIE, CSRF_COOKIE, UserId, set_cookie
from app.api.deps import AdminDB as DB
from app.api.deps import (
    BranderDep,
    CarouselDep,
    ModelsDep,
    ProviderDep,
    RefundsDB,
    Report,
    SettingsDep,
    get_admin_session_store,
    get_example_media,
    get_nalog_gateway,
    get_session_store,
    get_storage,
    receipts_repository,
)
from app.api.limits import ADMIN_LOGIN
from app.api.photos.media import redirect_to
from app.api.photos.routes import DraftCookie
from app.application.admin import service
from app.application.auth.sessions import SessionStore
from app.application.catalog.seal import ExampleMedia
from app.application.config import AppConfig
from app.application.funnel import service as funnel
from app.application.generation.catalog import ModelCatalog
from app.application.generation.service import is_photo
from app.application.payments.refunds import RefundReason, refund_order
from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.application.receipts import service as receipts
from app.application.receipts.ports import AuthExpired, NalogGateway, NalogRequestError
from app.application.receipts.ports import Repository as ReceiptsRepository
from app.application.receipts.readiness import ReceiptsReadiness
from app.domain.catalog.contract import ContractError
from app.domain.catalog.entities import Category, Product, Template
from app.domain.catalog.fields import MAX_FIELDS, FieldDef, InputValues, parse
from app.domain.catalog.media import PhotoInputs
from app.domain.catalog.recipe import GenerationRecipe
from app.domain.errors import (
    AppError,
    LoginRequiredError,
    NotFoundError,
    RejectedError,
    UnavailableError,
)
from app.domain.generation.entities import TemplateRun
from app.domain.generation.execution import InvalidVideoError
from app.domain.generation.models import VideoModel
from app.domain.reporting.projections import (
    GenerationDetail,
    GenerationRow,
    Page,
    PaymentRow,
    Summary,
    UserOrderRow,
    UserRow,
)
from app.domain.statuses import GenerationStatus, OrderStatus, RefundRecordStatus
from app.infrastructure.persistence.deps import get_session

Storage = Annotated[ObjectStorage, Depends(get_storage)]
log = logging.getLogger(__name__)


AdminStore = Annotated[SessionStore, Depends(get_admin_session_store)]
AdminCookie = Annotated[str | None, Cookie(alias=ADMIN_COOKIE)]
ADMIN_SUBJECT = uuid.UUID(int=0)


def require_admin(settings: SettingsDep, store: AdminStore, token: AdminCookie = None) -> bool:
    if not service.admin_enabled(settings=settings):
        raise NotFoundError("not_found")
    if not token or not 20 <= len(token) <= 100 or store.get(token) != ADMIN_SUBJECT:
        raise LoginRequiredError("admin_login_required")
    return True


Admin = Annotated[bool, Depends(require_admin)]

router = APIRouter(prefix="/admin", tags=["admin"])


class ProductAdminOut(BaseModel):
    """Готовый шаблон: рецепт только для чтения, пример — загрузка или генерация."""

    id: int
    slug: str
    title: str
    description: str
    prompt: str
    fields: list[FieldDef]
    generation: GenerationRecipe
    duration_s: int
    price_rub: int
    example_url: str
    poster_url: str
    example_inputs: dict[str, str]
    sort_order: int
    is_active: bool
    category_id: int | None = None
    orders: int
    created_at: datetime

    @classmethod
    def of(cls, s: Product, orders: int) -> "ProductAdminOut":
        inputs = s.example_snapshot.get("inputs")
        return cls(
            id=s.id,
            slug=s.slug,
            title=s.title,
            description=s.description,
            prompt=s.prompt,
            fields=parse(s.fields),
            generation=GenerationRecipe.model_validate(s.generation_config),
            duration_s=s.duration_s,
            price_rub=s.price_kopecks // 100,
            example_url=f"/api/admin/products/{s.id}/example",
            poster_url=f"/api/admin/products/{s.id}/poster",
            example_inputs={str(k): str(v) for k, v in inputs.items()}
            if isinstance(inputs, dict)
            else {},
            sort_order=s.sort_order,
            is_active=s.is_active,
            category_id=s.category_id,
            orders=orders,
            created_at=s.created_at,
        )


class ProductPatch(BaseModel):
    """Менять у готового шаблона можно только это; всё прочее запрос отклоняет."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, min_length=1, max_length=300)
    price_rub: int | None = Field(default=None, ge=1, le=100_000)
    sort_order: int | None = None
    is_active: bool | None = None
    category_id: int | None = None


class TemplateRecipe(BaseModel):
    """Рецепт черновика как его выбрал основатель; может быть ещё не полным."""

    kind: Literal["video", "photo"] = "video"
    model: str | None = None
    image_mode: Literal["first_frame", "references"] | None = None
    resolution: str | None = None
    audio: bool = True


class TemplateOut(BaseModel):
    id: int
    slug: str
    title: str
    description: str
    prompt: str
    fields: list[FieldDef]
    generation: TemplateRecipe
    duration_s: int
    price_rub: int | None
    sample_inputs: dict[str, str]
    kind: Literal["video", "photo"]
    # Что не так с промтом по контракту переменных; None — промт в порядке.
    contract_error: str | None
    updated_at: datetime

    @classmethod
    def of(cls, d: Template, settings: AppConfig, models: ModelCatalog) -> "TemplateOut":
        try:
            compiled: object = service.template_contract(d, models)
            error = compiled.details if isinstance(compiled, ContractError) else None
        except AppError as e:
            error = f"модель видео недоступна ({e.code})"
        return cls(
            contract_error=error,
            id=d.id,
            slug=d.slug,
            title=d.title,
            description=d.description,
            prompt=d.prompt,
            fields=parse(d.fields),
            generation=TemplateRecipe.model_validate(
                {k: v for k, v in (d.generation_config or {}).items() if k in service.RECIPE_KEYS}
            ),
            duration_s=d.duration_s,
            price_rub=None if d.price_kopecks is None else d.price_kopecks // 100,
            sample_inputs=d.sample_inputs or {},
            kind="photo" if service.template_kind(d) == "photo" else "video",
            updated_at=d.updated_at,
        )


class TemplateIn(BaseModel):
    """Черновик сохраняется и неполным; полнота проверяется при запуске генерации."""

    model_config = ConfigDict(extra="forbid")

    slug: str | None = Field(default=None, pattern=r"^[a-z0-9-]{0,64}$")
    title: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    prompt: str | None = Field(default=None, max_length=4000)
    kind: Literal["video", "photo"] | None = None
    model: str | None = Field(default=None, max_length=120)
    image_mode: Literal["first_frame", "references"] | None = None
    resolution: str | None = Field(default=None, max_length=20, pattern=r"^[A-Za-z0-9.]*$")
    audio: bool | None = None
    price_rub: int | None = Field(default=None, ge=1, le=100_000)
    sample_inputs: InputValues | None = Field(default=None, max_length=MAX_FIELDS)


class LoginIn(BaseModel):
    login: str = Field(max_length=100)
    password: str = Field(max_length=200)


@router.post("/login", dependencies=[Depends(ADMIN_LOGIN)])
def login(
    settings: SettingsDep,
    body: LoginIn,
    request: Request,
    response: Response,
    store: AdminStore,
    old: AdminCookie = None,
) -> dict[str, bool]:
    s = settings
    service.check_credentials(body.login, body.password, settings=settings)
    if old:
        store.delete(old)
    ttl = s.admin_session_hours * 3600
    set_cookie(request, response, ADMIN_COOKIE, store.create(ADMIN_SUBJECT, ttl), ttl, True)
    if not request.cookies.get(CSRF_COOKIE):
        set_cookie(request, response, CSRF_COOKIE, secrets.token_urlsafe(32), ttl, False)
    return {"admin": True}


@router.post("/logout", status_code=204)
def logout(store: AdminStore, response: Response, token: AdminCookie = None) -> Response:
    if token:
        store.delete(token)
    response.status_code = 204
    response.delete_cookie(ADMIN_COOKIE, path="/")
    return response


@router.get("/me")
def me(_: Admin) -> dict[str, bool]:
    return {"admin": True}


class VideoModelsOut(BaseModel):
    """Полный каталог RouterAI, годный для наших товаров: ролики 9:16 и картинки 3:4."""

    provider: str
    models: list[VideoModel]


@router.get("/video-models")
def list_video_models(settings: SettingsDep, models: ModelsDep, _: Admin) -> VideoModelsOut:
    """Все подходящие модели с живыми возможностями и ценами; выбор — за основателем."""
    return VideoModelsOut(
        provider=settings.generation_provider, models=service.suitable_models(models)
    )


# Студия: черновики и их генерации


@router.get("/templates")
def list_templates(
    settings: SettingsDep, models: ModelsDep, session: DB, _: Admin
) -> list[TemplateOut]:
    return [TemplateOut.of(d, settings, models) for d in service.list_templates(session)]


@router.post("/templates", status_code=status.HTTP_201_CREATED)
def create_template(
    settings: SettingsDep, models: ModelsDep, body: TemplateIn, session: DB, _: Admin
) -> TemplateOut:
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    d = service.create_template(session, data, settings=settings, catalog=models)
    return TemplateOut.of(d, settings, models)


@router.patch("/templates/{template_id}")
def update_template(
    template_id: int,
    settings: SettingsDep,
    models: ModelsDep,
    body: TemplateIn,
    session: DB,
    _: Admin,
) -> TemplateOut:
    changes = body.model_dump(exclude_unset=True)
    d = service.update_template(session, template_id, changes, settings=settings, catalog=models)
    return TemplateOut.of(d, settings, models)


class ContractIn(BaseModel):
    prompt: str = Field(max_length=4000)
    kind: Literal["video", "photo"] = "video"
    model: str = Field(default="", max_length=120)
    image_mode: Literal["first_frame", "references"] = "first_frame"
    resolution: str = Field(default="", max_length=20, pattern=r"^[A-Za-z0-9.]*$")
    audio: bool = True


class ContractOut(BaseModel):
    """Поля клиента и длительность, которые получатся из промта, или что в нём не так."""

    fields: list[FieldDef]
    duration_s: int | None
    error: str | None


@router.post("/prompt-contract")
def prompt_contract(body: ContractIn, models: ModelsDep, _: Admin) -> ContractOut:
    recipe = body.model_dump(exclude={"prompt"})
    compiled = service.contract_for(body.prompt, recipe, models)
    if isinstance(compiled, ContractError):
        return ContractOut(fields=[], duration_s=None, error=compiled.details)
    return ContractOut(fields=parse(compiled.fields), duration_s=compiled.duration_s, error=None)


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(template_id: int, session: DB, _: Admin) -> Response:
    service.delete_template(session, template_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class PreviewOut(BaseModel):
    prompt: str
    details: list[tuple[str, str]]


@router.post("/templates/{template_id}/preview")
def preview_prompt(
    template_id: int, settings: SettingsDep, models: ModelsDep, session: DB, _: Admin
) -> PreviewOut:
    """Промпт по сохранённому черновику и его данным примера."""
    r = service.preview_prompt(session, template_id, settings=settings, catalog=models)
    return PreviewOut(prompt=r.prompt, details=r.details)


class RunOut(BaseModel):
    id: uuid.UUID
    template_id: int | None
    product_id: int | None
    title: str
    prompt: str
    duration_s: int
    resolution: str
    provider: str
    status: GenerationStatus
    cost_rub: float
    model: str
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    video_ready: bool
    frame_ready: bool
    kind: Literal["video", "photo"] = "video"

    @classmethod
    def of(cls, r: TemplateRun, session: DB) -> "RunOut":
        card = (r.recipe_snapshot or {}).get("template")
        return cls(
            id=r.id,
            template_id=r.template_id,
            product_id=r.product_id,
            title=str(card.get("title", "")) if isinstance(card, dict) else "",
            prompt=r.prompt,
            duration_s=r.duration_s,
            resolution=r.resolution,
            provider=r.provider,
            status=GenerationStatus(r.status),
            cost_rub=r.cost_kopecks / 100,
            model=r.model,
            error=r.error,
            created_at=r.created_at,
            finished_at=r.finished_at,
            frame_ready=service.run_preview_key(session, r) is not None,
            video_ready=r.status == "succeeded" and r.video_s3_key is not None,
            kind="photo" if is_photo(r.recipe_snapshot) else "video",
        )


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    photo_inputs: PhotoInputs = Field(default_factory=dict, max_length=MAX_FIELDS)
    request_id: uuid.UUID


@router.post("/templates/{template_id}/runs", status_code=status.HTTP_201_CREATED)
def create_run(
    template_id: int,
    settings: SettingsDep,
    models: ModelsDep,
    body: RunIn,
    session: DB,
    storage: Storage,
    user_id: UserId,
    _: Admin,
    draft: DraftCookie = None,
) -> RunOut:
    run = service.create_run(
        session,
        template_id=template_id,
        **body.model_dump(),
        draft=draft,
        user_id=user_id,
        model_catalog=models,
        settings=settings,
    )
    return RunOut.of(run, session)


@router.post("/templates/{template_id}/example", status_code=status.HTTP_201_CREATED)
def publish_example(
    template_id: int,
    models: ModelsDep,
    session: DB,
    media: Annotated[ExampleMedia, Depends(get_example_media)],
    _: Admin,
    file: Annotated[UploadFile, File()],
) -> ProductAdminOut:
    """Создаёт выключенный товар из загруженного примера и удаляет шаблон."""
    data = file.file.read(service.EXAMPLE_MAX_BYTES + 1)
    product = service.publish_uploaded_example(
        session,
        template_id,
        data,
        catalog=models,
        media=media,
    )
    return ProductAdminOut.of(product, 0)


class StudioOut(BaseModel):
    provider: str
    spent_today_rub: float
    runs: list[RunOut]


@router.get("/studio")
def studio_state(settings: SettingsDep, session: DB, _: Admin) -> StudioOut:
    st = service.template_run_state(session, settings=settings)
    return StudioOut(
        provider=st.provider,
        spent_today_rub=st.spent_today_kopecks / 100,
        runs=[RunOut.of(r, session) for r in st.runs],
    )


@router.delete("/studio/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_run(run_id: uuid.UUID, session: DB, storage: Storage, _: Admin) -> Response:
    """Удаляет прогон и его файлы. Шаблон не трогает.

    Идущую генерацию и прогон с готовым видео удалить нельзя.
    """
    service.delete_run(session, storage, run_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/studio/runs/{run_id}/frame")
def run_frame(run_id: uuid.UUID, session: DB, storage: Storage, _: Admin) -> Response:
    run = service.get_run(session, run_id)
    key = service.run_preview_key(session, run)
    if key is None:
        raise NotFoundError("not_found")
    return redirect_to(storage, key)


@router.get("/studio/runs/{run_id}/video")
def run_video(
    run_id: uuid.UUID, session: DB, storage: Storage, _: Admin, download: bool = False
) -> Response:
    key = service.run_video_key(session, run_id)
    return redirect_to(storage, key, f"studio-{run_id}.mp4" if download else None)


# Готовые шаблоны


@router.get("/products")
def list_products(session: DB, _: Admin) -> list[ProductAdminOut]:
    counts = service.orders_count(session)
    return [ProductAdminOut.of(s, counts.get(s.id, 0)) for s in service.list_products(session)]


@router.patch("/products/{product_id}")
def update_product(product_id: int, body: ProductPatch, session: DB, _: Admin) -> ProductAdminOut:
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if "category_id" in body.model_fields_set:
        changes["category_id"] = body.category_id
    s = service.update_product(session, product_id, changes)
    return ProductAdminOut.of(s, service.orders_count(session).get(s.id, 0))


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, session: DB, storage: Storage, _: Admin) -> Response:
    """Удаляет видео насовсем; заказы и их ролики остаются."""
    service.delete_product(session, storage, product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class CheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    photo_inputs: PhotoInputs = Field(default_factory=dict, max_length=MAX_FIELDS)
    inputs: InputValues = Field(default_factory=dict, max_length=MAX_FIELDS)
    request_id: uuid.UUID


@router.post("/products/{product_id}/checks", status_code=status.HTTP_201_CREATED)
def create_product_check(
    product_id: int,
    body: CheckIn,
    settings: SettingsDep,
    models: ModelsDep,
    session: DB,
    report: Report,
    user_id: UserId,
    _: Admin,
    draft: DraftCookie = None,
) -> GenerationDetail:
    """Проверка готового товара как у покупателя, без оплаты через Robokassa."""
    order = service.start_product_check(
        session,
        product_id=product_id,
        photo_inputs=body.photo_inputs,
        inputs=body.inputs,
        request_id=body.request_id,
        draft=draft,
        user_id=user_id,
        model_catalog=models,
        settings=settings,
    )
    detail = report.order_detail(order.id)
    if detail is None:
        raise NotFoundError("not_found")
    return detail


@router.get("/products/{product_id}/checks")
def list_product_checks(
    product_id: int, session: DB, report: Report, _: Admin
) -> list[GenerationDetail]:
    """Админские проверки этого товара, новые сверху."""
    service.product(session, product_id)
    return report.product_checks(product_id)


@router.post("/products/{product_id}/template", status_code=status.HTTP_201_CREATED)
def template_from_product(
    product_id: int, settings: SettingsDep, models: ModelsDep, session: DB, _: Admin
) -> TemplateOut:
    """Новый вариант видео делается в Студии из шаблона с копией его настроек."""
    return TemplateOut.of(service.template_from_product(session, product_id), settings, models)


@router.get("/products/{product_id}/example")
def get_example(
    product_id: int, session: DB, storage: Storage, _: Admin, download: bool = False
) -> Response:
    s = service.product(session, product_id)
    name = s.example_video_s3_key.rsplit("/", 1)[-1]
    suffix = name.rsplit(".", 1)[-1] if "." in name else "mp4"
    return redirect_to(storage, s.example_video_s3_key, f"{s.slug}.{suffix}" if download else None)


@router.get("/products/{product_id}/poster")
def get_poster(product_id: int, session: DB, storage: Storage, _: Admin) -> Response:
    return redirect_to(storage, service.product(session, product_id).poster_s3_key)


# «Скачать с баннером»: тот же пример шаблона, баннер сайта вверху кадра.
# Клиенты получают файлы без баннера; этот файл — только для публикации.
class SocialVideoOut(BaseModel):
    url: str
    download_url: str


def _social_is_photo(s: Product) -> bool:
    return (s.generation_config or {}).get("kind") == "photo"


def _social_key(s: Product, brander_version: str) -> str:
    source = hashlib.sha256(s.example_video_s3_key.encode()).hexdigest()[:12]
    ext = "jpg" if _social_is_photo(s) else "mp4"
    return f"social/product-{s.id}-{source}-{brander_version}.{ext}"


@router.post("/products/{product_id}/social")
def make_social_video(
    product_id: int, session: DB, storage: Storage, brand: BranderDep, _: Admin
) -> SocialVideoOut:
    """Готовит фото или ролик для соцсетей (раз на пример и версию баннера), без нейросетей."""
    s = service.product(session, product_id)
    photo = _social_is_photo(s)
    key = _social_key(s, brand.version)
    if not storage.exists(key):
        try:
            source = storage.get(s.example_video_s3_key)
            branded = brand.image(source) if photo else brand(source)
        except (InvalidVideoError, ObjectNotFoundError) as error:
            raise RejectedError("social_video_failed") from error
        storage.put(key, branded, "image/jpeg" if photo else "video/mp4")
    url = f"/api/admin/products/{product_id}/social"
    return SocialVideoOut(url=url, download_url=f"{url}?download=true")


@router.get("/products/{product_id}/social")
def get_social_video(
    product_id: int,
    session: DB,
    storage: Storage,
    brand: BranderDep,
    _: Admin,
    download: bool = False,
) -> Response:
    s = service.product(session, product_id)
    key = _social_key(s, brand.version)
    if not storage.exists(key):
        raise NotFoundError("not_found")
    ext = "jpg" if _social_is_photo(s) else "mp4"
    return redirect_to(storage, key, f"{s.slug}-social.{ext}" if download else None)


class CarouselSlideOut(BaseModel):
    index: int
    url: str
    download_url: str


class CarouselOut(BaseModel):
    slides: list[CarouselSlideOut]


def _carousel_key(s: Product, version: str, index: int) -> str:
    source = hashlib.sha256(s.example_video_s3_key.encode()).hexdigest()[:12]
    return f"social/product-{s.id}-carousel-{source}-{version}-{index}.jpg"


def _carousel_slide_out(product_id: int, index: int) -> CarouselSlideOut:
    url = f"/api/admin/products/{product_id}/carousel/{index}"
    return CarouselSlideOut(index=index, url=url, download_url=f"{url}?download=true")


@router.post("/products/{product_id}/carousel")
def make_social_carousel(
    product_id: int, session: DB, storage: Storage, carousel: CarouselDep, _: Admin
) -> CarouselOut:
    """Собирает пять кадров карусели для фототовара. Скачиваются по одному, без архива."""
    s = service.product(session, product_id)
    if not _social_is_photo(s):
        raise RejectedError("carousel_photo_only")
    keys = [
        _carousel_key(s, carousel.version, index) for index in range(1, carousel.slide_count + 1)
    ]
    if not all(storage.exists(key) for key in keys):
        try:
            slides = carousel.render(
                storage.get(s.example_video_s3_key),
                title=s.title,
                price_kopecks=s.price_kopecks,
            )
        except (InvalidVideoError, ObjectNotFoundError) as error:
            raise RejectedError("carousel_failed") from error
        if len(slides) != carousel.slide_count:
            raise RejectedError("carousel_failed")
        for key, data in zip(keys, slides, strict=True):
            storage.put(key, data, "image/jpeg")
    return CarouselOut(
        slides=[
            _carousel_slide_out(product_id, index) for index in range(1, carousel.slide_count + 1)
        ]
    )


@router.get("/products/{product_id}/carousel/{index}")
def get_social_carousel_slide(
    product_id: int,
    index: int,
    session: DB,
    storage: Storage,
    carousel: CarouselDep,
    _: Admin,
    download: bool = False,
) -> Response:
    if index < 1 or index > carousel.slide_count:
        raise NotFoundError("not_found")
    s = service.product(session, product_id)
    if not _social_is_photo(s):
        raise RejectedError("carousel_photo_only")
    key = _carousel_key(s, carousel.version, index)
    if not storage.exists(key):
        raise NotFoundError("not_found")
    name = f"{s.slug}-{index}.jpg" if download else None
    return redirect_to(storage, key, name)


# HTTP-слой проекций: авторизация та же, что у конструктора; никаких публичных таблиц.


class CategoryOut(BaseModel):
    id: int
    name: str
    slug: str
    kind: Literal["video", "photo"]
    sort_order: int
    created_at: datetime

    @classmethod
    def of(cls, record: Category) -> "CategoryOut":
        return cls(
            id=record.id,
            name=record.name,
            slug=record.slug,
            kind="photo" if record.kind == "photo" else "video",
            sort_order=record.sort_order,
            created_at=record.created_at,
        )


class CategoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    kind: Literal["video", "photo"]
    sort_order: int = 0


class CategoryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,64}$")
    kind: Literal["video", "photo"] | None = None
    sort_order: int | None = None


@router.get("/categories")
def list_categories(session: DB, _: Admin) -> list[CategoryOut]:
    return [CategoryOut.of(record) for record in service.list_categories(session)]


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryIn, session: DB, _: Admin) -> CategoryOut:
    return CategoryOut.of(service.create_category(session, body.model_dump()))


@router.patch("/categories/{category_id}")
def update_category(category_id: int, body: CategoryPatch, session: DB, _: Admin) -> CategoryOut:
    return CategoryOut.of(
        service.update_category(session, category_id, body.model_dump(exclude_unset=True))
    )


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: int, session: DB, _: Admin) -> Response:
    service.delete_category(session, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


BuyerSessions = Annotated[SessionStore, Depends(get_session_store)]


@router.get("/summary")
def summary(
    report: Report,
    settings: SettingsDep,
    _: Admin,
    period: Literal["today", "week", "month", "all"] = "all",
) -> Summary:
    return report.summary(period, money_since=settings.profit_since)


@router.get("/users")
def users(
    report: Report,
    _: Admin,
    search: str = Query(default="", max_length=254),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[UserRow]:
    return report.users(search, limit, offset)


@router.get("/users/{user_id}/orders")
def user_orders(
    user_id: uuid.UUID,
    report: Report,
    _: Admin,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[UserOrderRow]:
    """Заказы пользователя, новые сверху. Без молчаливого обрезания хвоста."""
    return report.user_orders(user_id, limit, offset)


@router.get("/generations")
def generations(
    report: Report,
    _: Admin,
    search: str = Query(default="", max_length=254),
    status: str = Query(
        default="",
        pattern="^(|queued|submitting|running|succeeded|failed|submission_unknown)$",
    ),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[GenerationRow]:
    """История генераций всех покупателей, новые сверху."""
    return report.generations(search, status, limit, offset)


@router.get("/orders/{order_id}")
def order_detail(order_id: uuid.UUID, report: Report, _: Admin) -> GenerationDetail:
    """Карточка генерации: статус, расход, промпт и входные фото. id заказа в ответе — для файла."""
    detail = report.order_detail(order_id)
    if detail is None:
        raise NotFoundError("not_found")
    return detail


@router.get("/orders/{order_id}/photos/{position}")
def admin_order_photo(
    order_id: uuid.UUID,
    position: int,
    report: Report,
    storage: Storage,
    _: Admin,
) -> Response:
    """Входное фото этой генерации: редирект на подписанную ссылку. Чужие фото недоступны."""
    key = report.order_photo_key(order_id, position)
    if key is None:
        raise NotFoundError("not_found")
    return redirect_to(storage, key)


@router.get("/orders/{order_id}/video")
def admin_order_video(
    order_id: uuid.UUID,
    report: Report,
    storage: Storage,
    _: Admin,
    download: bool = False,
) -> Response:
    """Готовый ролик покупателя для просмотра в админке: редирект на подписанную ссылку S3."""
    key = report.order_video_key(order_id)
    if key is None:
        raise NotFoundError("not_found")
    suffix = key.rsplit(".", 1)[-1] if "." in key.rsplit("/", 1)[-1] else "mp4"
    return redirect_to(
        storage,
        key,
        f"videograph-{order_id}.{suffix}" if download else None,
    )


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: uuid.UUID,
    session: DB,
    storage: Storage,
    sessions: BuyerSessions,
    settings: SettingsDep,
    _: Admin,
) -> Response:
    service.delete_user(
        session,
        storage,
        sessions,
        user_id,
        secret=settings.secret_key.get_secret_value().encode(),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/payments/{payment_id}")
def payment(payment_id: uuid.UUID, report: Report, _: Admin) -> PaymentRow:
    """Одна запись платежа — чтобы после возврата карточка читала статус с сервера."""
    row = report.payment(payment_id)
    if row is None:
        raise NotFoundError("payment_not_found")
    return row


@router.get("/payments")
def payments(
    report: Report,
    _: Admin,
    search: str = Query(default="", max_length=254),
    status: str = Query(default="", pattern="^(|created|pending|succeeded|canceled|unknown)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[PaymentRow]:
    return report.payments(search, status, limit, offset)


@router.delete("/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_payment(payment_id: uuid.UUID, session: DB, storage: Storage, _: Admin) -> Response:
    service.delete_payment(session, storage, payment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


Nalog = Annotated[NalogGateway, Depends(get_nalog_gateway)]
ReceiptsDB = Annotated[ReceiptsRepository, Depends(receipts_repository)]


@router.get("/nalog")
def nalog_status(settings: SettingsDep, session: ReceiptsDB, _: Admin) -> dict[str, object]:
    readiness = ReceiptsReadiness.from_settings(settings)
    return receipts.connection_status(session, readiness)


@router.post("/nalog/connect")
def nalog_connect(settings: SettingsDep, gateway: Nalog, _: Admin) -> dict[str, bool]:
    if not ReceiptsReadiness.from_settings(settings).formation_ready:
        raise RejectedError("nalog_not_configured")
    try:
        receipts.reconnect(gateway)
    except AuthExpired as error:
        raise RejectedError("nalog_auth_expired") from error
    except NalogRequestError as error:
        raise UnavailableError(error.code) from error
    return {"ok": True}


class RefundIn(BaseModel):
    reason: RefundReason = Field(default="customer_request", examples=["customer_request"])


class RefundOut(BaseModel):
    order_id: uuid.UUID
    order_status: OrderStatus
    refund_id: uuid.UUID
    status: RefundRecordStatus
    amount_kopecks: int = Field(description="Сумма возврата в копейках")
    currency: Literal["RUB"] = "RUB"
    provider_refund_id: str | None
    created_at: datetime


@router.post(
    "/orders/{order_id}/refund",
    operation_id="admin_refund_order",
    summary="Вернуть деньги за заказ через Robokassa",
    description=(
        "Полный возврат. Повтор безопасен: тот же ключ идемпотентности, второй возврат "
        "не создаётся. Пока идёт генерация — 409 refund_not_allowed. Сбой Robokassa — 503 "
        "refund_unavailable, повторите запрос."
    ),
)
def refund(
    order_id: uuid.UUID,
    body: RefundIn,
    refunds: RefundsDB,
    provider: ProviderDep,
    _: Admin,
) -> RefundOut:
    result = refund_order(refunds, provider, order_id, body.reason)
    r = result.refund
    return RefundOut(
        order_id=result.order.id,
        order_status=OrderStatus(result.order.status),
        refund_id=r.id,
        status=RefundRecordStatus(r.status),
        amount_kopecks=r.amount_kopecks,
        provider_refund_id=r.provider_refund_id,
        created_at=r.created_at,
    )


class FunnelOut(BaseModel):
    site: int
    upload_page: int
    uploaded: int
    not_uploaded: int
    registered: int
    paid_users: int
    paid_users_period: int = 0
    paid_orders_period: int = 0
    unpaid_orders_period: int = 0
    revenue_kopecks: int
    tax_kopecks: int
    robokassa_fee_kopecks: int
    routerai_cost_kopecks: int
    preview_routerai_cost_kopecks: int = 0
    paid_routerai_cost_kopecks: int = 0
    net_kopecks: int
    photo_rejected: int = 0
    photo_reject_reasons: dict[str, int] = {}
    pay_step_opened: int = 0
    pay_button_clicked: int = 0
    order_created: int = 0
    payment_url_issued: int = 0
    pdf_downloaded: int = 0
    free_preview_started: int = 0
    free_preview_ready: int = 0
    free_preview_image_viewed: int = 0
    free_preview_limited: int = 0
    free_preview_to_pay: int = 0
    checkout_validation_errors: int = 0
    checkout_validation_error_reasons: dict[str, int] = {}


@router.get("/funnel")
def funnel_stats(
    session: Annotated[Session, Depends(get_session)],
    settings: SettingsDep,
    _: Admin,
    period: Literal["today", "week", "month", "all"] = "all",
) -> FunnelOut:
    data = funnel.stats(session, period, profit_since=settings.profit_since)
    return FunnelOut(
        site=data.site,
        upload_page=data.upload_page,
        uploaded=data.uploaded,
        not_uploaded=data.not_uploaded,
        registered=data.registered,
        paid_users=data.paid_users,
        paid_users_period=data.paid_users_period,
        paid_orders_period=data.paid_orders_period,
        unpaid_orders_period=data.unpaid_orders_period,
        revenue_kopecks=data.revenue_kopecks,
        tax_kopecks=data.tax_kopecks,
        robokassa_fee_kopecks=data.robokassa_fee_kopecks,
        routerai_cost_kopecks=data.routerai_cost_kopecks,
        preview_routerai_cost_kopecks=data.preview_routerai_cost_kopecks,
        paid_routerai_cost_kopecks=data.paid_routerai_cost_kopecks,
        net_kopecks=data.net_kopecks,
        photo_rejected=data.photo_rejected,
        photo_reject_reasons=data.photo_reject_reasons,
        pay_step_opened=data.pay_step_opened,
        pay_button_clicked=data.pay_button_clicked,
        order_created=data.order_created,
        payment_url_issued=data.payment_url_issued,
        pdf_downloaded=data.pdf_downloaded,
        free_preview_started=data.free_preview_started,
        free_preview_ready=data.free_preview_ready,
        free_preview_image_viewed=data.free_preview_image_viewed,
        free_preview_limited=data.free_preview_limited,
        free_preview_to_pay=data.free_preview_to_pay,
        checkout_validation_errors=data.checkout_validation_errors,
        checkout_validation_error_reasons=data.checkout_validation_error_reasons,
    )
