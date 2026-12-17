"""Точка входа FastAPI и корень сборки HTTP-приложения.

Здесь и только здесь порты из `app.api.deps` связываются с адаптерами из
`app.infrastructure`. Все маршруты живут под /api.
"""

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from app.api import deps, health
from app.api.admin import partners as admin_partners
from app.api.admin import promos as admin_promos
from app.api.admin import routes as admin
from app.api.auth import routes as auth
from app.api.auth.csrf import CsrfMiddleware
from app.api.catalog import routes as catalog
from app.api.docs import docs_router
from app.api.errors import install_error_handlers
from app.api.funnel import routes as funnel
from app.api.openapi import install_openapi, operation_id
from app.api.orders import routes as orders
from app.api.partners import routes as partners
from app.api.payments import routes as payments
from app.api.photos import preview_routes as photo_previews
from app.api.photos import routes as photos
from app.api.promo import routes as promo
from app.application.catalog.seal import ExampleMedia
from app.application.config import Environment
from app.application.orders.payments import Reopener
from app.application.photos.storage import ObjectStorage
from app.application.receipts.ports import NalogGateway
from app.application.reporting.queries import Reporting
from app.infrastructure.admin.repository import SqlRepository as SqlAdminRepository
from app.infrastructure.auth.mailer import get_http_mailer
from app.infrastructure.auth.repository import SqlRepository as SqlAuthRepository
from app.infrastructure.auth.sessions import get_admin_session_store, get_session_store
from app.infrastructure.catalog.repo import SqlProductRepo
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.generation.carousel import CarouselRenderer
from app.infrastructure.generation.catalog import video_models
from app.infrastructure.generation.media import SocialBanner
from app.infrastructure.generation.runner import example_media
from app.infrastructure.health import check_database, check_redis
from app.infrastructure.logging import configure_logging
from app.infrastructure.orders.repository import SqlRepository as SqlOrdersRepository
from app.infrastructure.payments.factory import make_payment_provider
from app.infrastructure.payments.repository import SqlRefundRepository
from app.infrastructure.persistence.deps import get_session
from app.infrastructure.persistence.session import get_sessionmaker
from app.infrastructure.photos.processor import CeleryPhotoProcessor, ImmediatePhotoProcessor
from app.infrastructure.razbor.preview_runner import (
    CeleryFreePreviewProcessor,
    ImmediateFreePreviewProcessor,
)
from app.infrastructure.photos.repo import SqlPhotoRepo
from app.infrastructure.photos.s3 import get_storage
from app.infrastructure.ratelimit import get_limiter
from app.infrastructure.razbor.engine_adapter import pick_color_shades
from app.infrastructure.razbor.pdf import render_pdf as render_razbor_pdf
from app.infrastructure.razbor.style_guide import with_style_guide
from app.infrastructure.receipts.nalog import NalogClient
from app.infrastructure.receipts.repository import SqlRepository as SqlReceiptsRepository
from app.infrastructure.reporting.sqlalchemy import SqlReportingRepository

DB = Annotated[Session, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]


def _through(provider: Callable[..., Any]) -> Callable[..., Any]:
    """Порт берёт значение из адаптера через Depends, чтобы адаптер можно было подменить."""

    def resolve(value: Any = Depends(provider)) -> Any:  # noqa: B008
        return value

    return resolve


def _per_session(factory: Callable[[Session], Any]) -> Callable[..., Any]:
    """Адаптер на сессии запроса: одна сессия БД на весь запрос."""

    def provide(session: DB) -> Any:
        return factory(session)

    return provide


def _photo_repo() -> Iterator[SqlPhotoRepo]:
    with get_sessionmaker()() as session:
        yield SqlPhotoRepo(session)


def _nalog_gateway(session: DB, settings: Config) -> NalogGateway:
    password = settings.npd_password.get_secret_value() if settings.npd_password else None
    return NalogClient(
        inn=settings.npd_inn,
        password=password,
        secret=settings.secret_key.get_secret_value(),
        store=SqlReceiptsRepository(session),
    )


def _example_media(storage: Annotated[ObjectStorage, Depends(get_storage)]) -> ExampleMedia:
    return example_media(storage)


def _free_preview_processor(
    session: DB,
    storage: Annotated[ObjectStorage, Depends(deps.get_storage)],
    settings: Config,
) -> ImmediateFreePreviewProcessor | CeleryFreePreviewProcessor:
    if settings.environment is Environment.TEST:
        return ImmediateFreePreviewProcessor(session, storage, settings)
    return CeleryFreePreviewProcessor()


def _photo_processor() -> ImmediatePhotoProcessor | CeleryPhotoProcessor:
    # На стенде VG_ENVIRONMENT=local, и раньше проверка шла внутри API.
    # API упирался в лимит 512 МБ, уходил в подкачку и после ответа нейронки
    # поднимал себя с диска десятки секунд. Проверку забирает процесс разбора:
    # у него лимит 900 МБ. В тестах оставляем проверку в том же процессе.
    if get_settings().environment is Environment.TEST:
        return ImmediatePhotoProcessor()
    return CeleryPhotoProcessor()


@contextmanager
def _reopen_orders() -> Iterator[SqlOrdersRepository]:
    with get_sessionmaker()() as session:
        yield SqlOrdersRepository(session)


def _orders_reopener() -> Reopener | None:
    if get_settings().environment is Environment.PRODUCTION:
        return _reopen_orders
    return None


def _dispatch_regen(report_id: uuid.UUID) -> None:
    from app.infrastructure.celery_app import regenerate_razbor

    regenerate_razbor.delay(str(report_id))


def _regen_dispatch() -> Callable[[uuid.UUID], None] | None:
    if get_settings().environment is Environment.TEST:
        return None
    return _dispatch_regen


def _start_paid_now() -> None:
    from app.infrastructure.celery_app import start_paid

    start_paid.delay()


def _paid_kick() -> Callable[[], None] | None:
    # Прод на Aeza работает с VG_ENVIRONMENT=local, и раньше толчок там был выключен:
    # отчёт создавал планировщик раз в 15 с, задачу слал ещё через 15 с (до 30 с простоя).
    if get_settings().environment is Environment.TEST:
        return None
    return _start_paid_now


def wire(app: FastAPI) -> None:
    o = app.dependency_overrides
    o[deps.get_settings] = _through(get_settings)
    o[deps.video_models] = lambda: video_models
    social_banner = SocialBanner()
    o[deps.get_social_brander] = lambda: social_banner
    social_carousel = CarouselRenderer()
    o[deps.get_social_carousel] = lambda: social_carousel
    o[deps.get_checks] = lambda: {"database": check_database, "redis": check_redis}
    o[deps.get_limiter] = _through(get_limiter)
    o[deps.get_mailer] = _through(get_http_mailer)
    o[deps.get_photo_processor] = _through(_photo_processor)
    o[deps.get_free_preview_processor] = _free_preview_processor
    o[deps.get_orders_reopener] = _orders_reopener
    o[deps.get_regen_dispatch] = _regen_dispatch
    o[deps.get_paid_kick] = _paid_kick
    o[deps.get_session_store] = _through(get_session_store)
    o[deps.get_admin_session_store] = _through(get_admin_session_store)
    o[deps.get_storage] = _through(get_storage)
    o[deps.get_example_media] = _example_media
    o[deps.get_razbor_pdf] = lambda: render_razbor_pdf
    o[deps.get_style_guide] = lambda: with_style_guide
    o[deps.get_color_picker] = lambda: pick_color_shades
    o[deps.get_photo_repo] = _through(_photo_repo)
    o[deps.get_catalog_repo] = _per_session(lambda session: SqlProductRepo(session))
    o[deps.auth_repository] = _per_session(lambda session: SqlAuthRepository(session))
    o[deps.orders_repository] = _per_session(lambda session: SqlOrdersRepository(session))
    o[deps.admin_repository] = _per_session(lambda session: SqlAdminRepository(session))
    o[deps.get_payment_provider] = make_payment_provider
    o[deps.refund_repository] = _per_session(lambda session: SqlRefundRepository(session))
    o[deps.get_reporting] = _per_session(lambda session: Reporting(SqlReportingRepository(session)))
    o[deps.get_receipts] = _per_session(lambda session: SqlReceiptsRepository(session))
    o[deps.receipts_repository] = _per_session(lambda session: SqlReceiptsRepository(session))
    o[deps.get_nalog_gateway] = _nalog_gateway


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    is_prod = settings.environment is Environment.PRODUCTION
    app = FastAPI(
        title="MyFace Style API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        generate_unique_id_function=operation_id,
    )
    install_error_handlers(app)
    install_openapi(app)
    app.include_router(health.router, prefix="/api")
    app.include_router(catalog.router, prefix="/api")
    app.add_middleware(CsrfMiddleware)
    app.include_router(auth.router, prefix="/api")
    app.include_router(photos.router, prefix="/api")
    app.include_router(photo_previews.router, prefix="/api")
    app.include_router(funnel.router, prefix="/api")
    app.include_router(orders.router, prefix="/api")
    app.include_router(partners.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    app.include_router(admin_partners.router, prefix="/api")
    app.include_router(admin_promos.router, prefix="/api")
    app.include_router(promo.router, prefix="/api")
    app.include_router(payments.router, prefix="/api")
    app.include_router(docs_router(app, admin_only=is_prod), prefix="/api")
    wire(app)
    return app


app = create_app()
