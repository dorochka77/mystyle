"""Зависимости HTTP-слоя: только порты, без реализаций.

Каждая функция здесь — точка подключения. Конкретные адаптеры (БД, S3, Redis, Robokassa,
почта) подставляет сборка в `backend/main.py` через `app.dependency_overrides`.
Без сборки вызов падает явно, а не уходит молча в боевую инфраструктуру.
"""

import uuid
from collections.abc import Callable
from typing import Annotated, Any, NoReturn, Protocol

from fastapi import Depends

from app.application.admin.ports import Repository as AdminRepository
from app.application.auth.mail import Mailer
from app.application.auth.ports import Repository as AuthRepository
from app.application.auth.sessions import SessionStore
from app.application.catalog.ports import ProductRepo
from app.application.catalog.seal import ExampleMedia
from app.application.config import AppConfig
from app.application.limits import Limiter
from app.application.orders.payments import Reopener
from app.application.orders.ports import Repository as OrdersRepository
from app.application.orders.service import ShadePicker
from app.application.payments.ports import RefundRepository
from app.application.photos.ports import PhotoRepo
from app.application.photos.processor import PhotoProcessor
from app.application.razbor.free_preview import FreePreviewProcessor
from app.application.photos.storage import ObjectStorage
from app.application.receipts.ports import NalogGateway, ReceiptsOutbox
from app.application.receipts.ports import Repository as ReceiptsRepository
from app.application.reporting.queries import Reporting
from app.domain.generation.models import VideoModel
from app.domain.payments.provider import PaymentProvider

VideoModels = Callable[[], tuple[VideoModel, ...]]
Checks = dict[str, Callable[[], bool]]
# Перекодирует ролик-референс в MP4 для моделей; бросает InvalidVideoError.


class SocialBrander(Protocol):
    """Наклеивает баннер сайта на фото или ролик для соцсетей; бросает InvalidVideoError."""

    version: str

    def __call__(self, data: bytes, /) -> bytes: ...

    def image(self, data: bytes, /) -> bytes: ...


def _unwired(name: str) -> NoReturn:
    raise RuntimeError(f"HTTP dependency '{name}' is not wired; see backend/main.py")


def get_settings() -> AppConfig:
    _unwired("get_settings")


def video_models() -> VideoModels:
    _unwired("video_models")


def get_social_brander() -> SocialBrander:
    _unwired("get_social_brander")


class SocialCarousel(Protocol):
    """Собирает кадры карусели для публикации фототовара; бросает InvalidVideoError."""

    version: str
    slide_count: int

    def render(self, example: bytes, /, *, title: str, price_kopecks: int) -> list[bytes]: ...


def get_social_carousel() -> SocialCarousel:
    _unwired("get_social_carousel")


def get_checks() -> Checks:
    _unwired("get_checks")


def get_limiter() -> Limiter:
    _unwired("get_limiter")


def get_mailer() -> Mailer:
    _unwired("get_mailer")


def get_session_store() -> SessionStore:
    _unwired("get_session_store")


def get_admin_session_store() -> SessionStore:
    _unwired("get_admin_session_store")


RazborPdfRenderer = Callable[[dict[str, Any], bytes, dict[str, bytes]], bytes]


def get_razbor_pdf() -> RazborPdfRenderer:
    _unwired("get_razbor_pdf")


StyleGuide = Callable[[dict[str, Any]], dict[str, Any]]


def get_style_guide() -> StyleGuide:
    """Дополняет отчёт образами и макияжем. Без подключения отчёт отдаётся как есть."""
    return lambda report: report


def get_color_picker() -> ShadePicker:
    """Оттенки для доплаты «Образ в других цветах». Без подключения предложить нечего."""
    return lambda report, look, n: []


def get_storage() -> ObjectStorage:
    _unwired("get_storage")


def get_example_media() -> ExampleMedia:
    _unwired("get_example_media")


def get_catalog_repo() -> ProductRepo:
    _unwired("get_catalog_repo")


def get_photo_repo() -> PhotoRepo:
    _unwired("get_photo_repo")


def auth_repository() -> AuthRepository:
    _unwired("auth_repository")


def orders_repository() -> OrdersRepository:
    _unwired("orders_repository")


def admin_repository() -> AdminRepository:
    _unwired("admin_repository")


def get_payment_provider() -> PaymentProvider:
    _unwired("get_payment_provider")


def get_reporting() -> Reporting:
    _unwired("get_reporting")


def get_receipts() -> ReceiptsOutbox:
    _unwired("get_receipts")


def receipts_repository() -> ReceiptsRepository:
    _unwired("receipts_repository")


def get_nalog_gateway() -> NalogGateway:
    _unwired("get_nalog_gateway")


def refund_repository() -> RefundRepository:
    _unwired("refund_repository")


def get_photo_processor() -> PhotoProcessor:
    _unwired("get_photo_processor")


def get_regen_dispatch() -> Callable[[uuid.UUID], None] | None:
    """На проде: задача перерисовки в очередь сразу. Иначе подхватит планировщик."""
    _unwired("get_regen_dispatch")


def get_paid_kick() -> Callable[[], None] | None:
    """На проде: сразу после оплаты разбор встаёт в очередь, не дожидаясь планировщика."""
    _unwired("get_paid_kick")


def get_orders_reopener() -> Reopener | None:
    """На проде: новая сессия после вызова платёжки. В тестах — None."""
    _unwired("get_orders_reopener")


SettingsDep = Annotated[AppConfig, Depends(get_settings)]
ModelsDep = Annotated[VideoModels, Depends(video_models)]
BranderDep = Annotated[SocialBrander, Depends(get_social_brander)]
CarouselDep = Annotated[SocialCarousel, Depends(get_social_carousel)]
AuthDB = Annotated[AuthRepository, Depends(auth_repository)]
OrdersDB = Annotated[OrdersRepository, Depends(orders_repository)]
AdminDB = Annotated[AdminRepository, Depends(admin_repository)]
Report = Annotated[Reporting, Depends(get_reporting)]
RefundsDB = Annotated[RefundRepository, Depends(refund_repository)]
ProviderDep = Annotated[PaymentProvider, Depends(get_payment_provider)]
ReceiptsDep = Annotated[ReceiptsOutbox, Depends(get_receipts)]


def get_free_preview_processor() -> FreePreviewProcessor:
    _unwired("get_free_preview_processor")
