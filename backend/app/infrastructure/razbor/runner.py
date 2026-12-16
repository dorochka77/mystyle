"""Сборка зависимостей разбора. Платные модели только при generation_provider=routerai."""

import io
import logging
from collections.abc import Callable
from typing import TypedDict

from PIL import Image
from sqlalchemy.orm import Session

from app.application.auth.mail import razbor_ready_mail
from app.application.photos.storage import ObjectNotFoundError
from app.application.razbor.service import Deps
from app.application.retention.service import purge_order_sources
from app.domain.orders.entities import Order
from app.domain.razbor.entities import COLORS_DONE, PORTRAIT, pdf_cache_name
from app.infrastructure.auth.mailer import get_smtp_mailer
from app.infrastructure.config import get_settings
from app.infrastructure.persistence.models import OrderReport, User
from app.infrastructure.photos.s3 import get_storage
from app.infrastructure.razbor import mock
from app.infrastructure.razbor.pdf import render_pdf
from app.infrastructure.razbor.style_guide import with_style_guide
from app.infrastructure.retention.repository import SqlRepository as RetentionRepository

log = logging.getLogger(__name__)

PORTRAIT_SIDE = 1200


class _Common(TypedDict):
    load_photo: Callable[[str], bytes]
    save_image: Callable[[str, bytes], None]
    cleanup_sources: Callable[[Order], None]
    make_portrait: Callable[[bytes], bytes]
    notify: Callable[[Order], None]
    notify_colors: Callable[[Order], None]
    delete_image: Callable[[str], None]
    makeup_map: Callable[[dict[str, object], bytes], bytes | None]


def regen_look(report: dict[str, object], variant: str) -> tuple[dict[str, object], str] | None:
    """Перегенерация: новый образ вместо старого и запрос к нейронке по нему."""
    from app.infrastructure.razbor import engine_adapter, studio

    look = engine_adapter.new_look(report, variant)
    return (look, studio.prompt(look)) if look is not None else None


def _mock_regen(report: dict[str, object], variant: str) -> tuple[dict[str, object], str] | None:
    looks = report.get("looks")
    for look in looks if isinstance(looks, list) else []:
        if isinstance(look, dict) and look.get("key") == variant:
            return look, f"mock {variant}"
    return None


def make_portrait(data: bytes) -> bytes:
    """Копия лица для PDF: не больше 1200 px по длинной стороне, JPEG без метаданных."""
    with Image.open(io.BytesIO(data)) as im:
        rgb = im.convert("RGB")
    rgb.thumbnail((PORTRAIT_SIDE, PORTRAIT_SIDE))
    out = io.BytesIO()
    rgb.save(out, "JPEG", quality=88)
    return out.getvalue()


def makeup_map(report: dict[str, object], image: bytes) -> bytes | None:
    """Карта макияжа на образе клиента. Модель точек лица грузится только в воркере."""
    from app.infrastructure.razbor.makeup_map import for_report

    return for_report(image, report)


def build_deps(session: Session) -> Deps:
    s = get_settings()
    storage = get_storage()

    def load_photo(photo_key: str) -> bytes:
        return storage.get(photo_key)

    def save_image(key: str, data: bytes) -> None:
        storage.put(key, data, "image/jpeg")

    def cleanup_sources(order: Order) -> None:
        # Исходное фото удаляем сразу после разбора, удачного или нет.
        purge_order_sources(RetentionRepository(session), order, storage.delete)

    def send_pdf(order: Order, *, update: bool) -> None:
        """Письмо с PDF: портрет и картинки уже в S3, исходник к этому моменту удалён.

        В PDF идут готовые наборы оттенков, поэтому письмо после доплаты несёт их страницы.
        """
        if order.user_id is None:
            return
        user = session.get(User, order.user_id)
        if user is None or not user.email:
            return
        report = session.query(OrderReport).filter_by(order_id=order.id).one_or_none()
        if report is None or report.status != "succeeded" or not report.report:
            return
        portrait_key = f"orders/{order.id}/razbor/{PORTRAIT}.jpg"
        try:
            photo = storage.get(portrait_key)
        except ObjectNotFoundError:
            log.error("razbor ready mail: no portrait order=%s", order.id)
            return
        images: dict[str, bytes] = {}
        for name, key in dict(report.image_keys or {}).items():
            try:
                images[name] = storage.get(key)
            except ObjectNotFoundError:
                log.error("razbor ready mail: missing image %s order=%s", name, order.id)
                return
        sets = [
            e
            for e in (report.color_sets or [])
            if isinstance(e, dict) and e.get("status") == COLORS_DONE
        ]
        data = {**dict(report.report), "color_sets": sets}
        pdf = render_pdf(with_style_guide(data), photo, images)
        cache_key = f"orders/{order.id}/razbor/{pdf_cache_name(sets)}"
        storage.put(cache_key, pdf, "application/pdf")
        mail = razbor_ready_mail(
            user.email,
            str(order.id),
            pdf,
            site=s.public_url,
            update=update,
            share_token=order.share_token,
        )
        get_smtp_mailer().send(mail)

    def notify(order: Order) -> None:
        send_pdf(order, update=False)

    def notify_colors(order: Order) -> None:
        send_pdf(order, update=True)

    common: _Common = {
        "load_photo": load_photo,
        "save_image": save_image,
        "cleanup_sources": cleanup_sources,
        "make_portrait": make_portrait,
        "notify": notify,
        "notify_colors": notify_colors,
        "delete_image": storage.delete,
        "makeup_map": makeup_map,
    }

    if s.generation_provider == "routerai":
        assert s.routerai_api_key is not None
        from app.infrastructure.razbor.drawing import RECOLOR_MODEL, SeedreamDrawer
        from app.infrastructure.razbor.engine_adapter import RazborEngine, colors_prompts
        from app.infrastructure.razbor.framing import prepare_for_draw
        from app.infrastructure.razbor.likeness import likeness

        key = s.routerai_api_key.get_secret_value()
        engine = RazborEngine(key)
        drawer = SeedreamDrawer(key)
        matte = SeedreamDrawer(key, model=RECOLOR_MODEL)
        from app.infrastructure.razbor.wish_llm import make_complete

        return Deps(
            check_photo=engine.check,
            analyze=engine.analyze,
            draw=drawer,
            max_parallel=12,
            recolor=SeedreamDrawer(key, model=RECOLOR_MODEL),
            wish_complete=make_complete(key),
            prepare_for_draw=lambda jpeg: prepare_for_draw(jpeg, matte),
            likeness=likeness,
            regen_look=regen_look,
            colors_prompts=colors_prompts,
            **common,
        )
    return Deps(
        check_photo=mock.check,
        analyze=mock.analyze,
        draw=mock.draw,
        max_parallel=2,
        regen_look=_mock_regen,
        colors_prompts=lambda look: (f"mock {look.get('key')}", f"mock {look.get('key')}"),
        **common,
    )
