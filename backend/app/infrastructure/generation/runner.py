"""Сборка зависимостей генерации для воркера: провайдер из настроек, S3 и почта."""

import io
import logging
from datetime import timedelta

from PIL import Image
from sqlalchemy.orm import Session

from app.application.auth.mail import Mail
from app.application.catalog.seal import ExampleMedia
from app.application.catalog.service import preview_key_for
from app.application.generation.service import Deps, is_photo
from app.application.generation.template_runs import TemplateRunDeps
from app.application.photos.service import photo_crop
from app.application.photos.storage import ObjectStorage
from app.application.retention.service import purge_order_sources, purge_template_run_sources
from app.domain.generation.execution import VideoProvider
from app.domain.generation.photo import image_type, result_type
from app.domain.orders.entities import Order
from app.domain.photos.entities import Photo
from app.domain.photos.frame import render_frame
from app.infrastructure.auth.mailer import get_smtp_mailer
from app.infrastructure.config import get_settings
from app.infrastructure.generation.media import (
    InvalidVideoError,
    extract_poster,
    extract_preview,
    normalize_social_video,
    probe_duration,
)
from app.infrastructure.generation.mock import MockVideoProvider
from app.infrastructure.generation.routerai import RouterAIProvider
from app.infrastructure.persistence.models import User
from app.infrastructure.photos.s3 import get_storage
from app.infrastructure.retention.repository import SqlRepository as RetentionRepository

_mock = MockVideoProvider()


log = logging.getLogger(__name__)


def store_result(storage: ObjectStorage, key: str, data: bytes) -> None:
    """Кладёт фото как есть, а ролик — уже в формате соцсетей."""
    if image_type(data) is None:
        data = normalize_social_video(data)
    storage.put(key, data, result_type(data))


def video_provider(kind: str | None = None) -> VideoProvider:
    s = get_settings()
    if (kind or s.generation_provider) == "routerai":
        assert s.routerai_api_key is not None
        return RouterAIProvider(s.routerai_api_key.get_secret_value())
    return _mock


# Провайдер скачивает ролик-референс при приёме задачи; ссылки дольше не живут.
REFERENCE_URL_TTL_S = 600


def build_deps(session: Session) -> Deps:
    s = get_settings()
    storage = get_storage()

    def load_photo(p: Photo) -> bytes:
        if p.s3_key is None:
            raise FileNotFoundError(str(p.id))
        return render_frame(storage.get(p.s3_key), photo_crop(p))

    def save_video(key: str, data: bytes) -> None:
        store_result(storage, key, data)

    def notify(order: Order) -> None:
        user = session.get(User, order.user_id) if order.user_id else None
        if user is None:
            return
        url = f"{s.public_url.rstrip('/')}/orders/{order.id}"
        what = "фото" if is_photo(order.recipe_snapshot) else "видео"
        get_smtp_mailer().send(
            Mail(
                to=user.email,
                subject=f"Ваше {what} готово",
                text=(
                    f"{what.capitalize()} готово. Посмотреть, скачать и поделиться:\n"
                    f"{url}\n\n"
                    "Ссылка открывается после входа по этому адресу почты.\n"
                    "myfacevideo — myfacevideo.ru"
                ),
            )
        )

    def cleanup_sources(order: Order) -> None:
        purge_order_sources(RetentionRepository(session), order, storage.delete)

    return Deps(
        video=video_provider(),
        max_parallel=s.generation_max_parallel,
        load_photo=load_photo,
        load_source=storage.get,
        save_video=save_video,
        deadline=timedelta(minutes=s.generation_deadline_minutes),
        notify=notify,
        cleanup_sources=cleanup_sources,
        share_url=lambda key: storage.url(key, ttl_seconds=REFERENCE_URL_TTL_S),
    )


def photo_poster(data: bytes) -> bytes:
    """Обложка фото-шаблона: картинка, уменьшенная до 720 px по ширине, JPEG."""
    with Image.open(io.BytesIO(data)) as source:
        image = source.convert("RGB")
        image.thumbnail((720, 1280))
        out = io.BytesIO()
        image.save(out, "JPEG", quality=85)
        return out.getvalue()


def example_media(storage: ObjectStorage) -> ExampleMedia:
    """Как положить загруженный или сгенерированный пример в хранилище."""

    def save_file(key: str, data: bytes) -> None:
        store_result(storage, key, data)

    def save_image(key: str, data: bytes) -> None:
        storage.put(key, data, "image/jpeg")

    def save_preview(poster: str, video: bytes) -> None:
        try:
            storage.put(preview_key_for(poster), extract_preview(video), "video/mp4")
        except InvalidVideoError:
            log.warning("preview_failed", extra={"poster": poster})

    return ExampleMedia(
        save_file=save_file,
        save_image=save_image,
        extract_poster=extract_poster,
        photo_poster=photo_poster,
        save_preview=save_preview,
        probe_duration=probe_duration,
    )


def build_template_run_deps(session: Session) -> TemplateRunDeps:
    s = get_settings()
    storage = get_storage()

    def save_video(key: str, data: bytes) -> None:
        store_result(storage, key, data)

    def save_image(key: str, data: bytes) -> None:
        storage.put(key, data, "image/jpeg")

    def save_preview(poster: str, video: bytes) -> None:
        try:
            storage.put(preview_key_for(poster), extract_preview(video), "video/mp4")
        except InvalidVideoError:
            log.warning("preview_failed", extra={"poster": poster})

    return TemplateRunDeps(
        video=video_provider(),
        max_parallel=s.generation_max_parallel,
        load=storage.get,
        save_image=save_image,
        extract_poster=extract_poster,
        save_preview=save_preview,
        delete_source=storage.delete,
        cleanup_run=lambda run: purge_template_run_sources(
            RetentionRepository(session), run, storage.delete
        ),
        save_video=save_video,
        share_url=lambda key: storage.url(key, ttl_seconds=REFERENCE_URL_TTL_S),
        photo_poster=photo_poster,
    )
