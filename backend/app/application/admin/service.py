"""Админка: вход, шаблоны Студии, готовые видео (товары) и их генерации.

Шаблон редактируется свободно. Товар появляется после загрузки готового примера
или после удачной генерации в Студии (см. generation/template_runs.py).
У готового видео меняются только название, описание, цена, категория, порядок в ленте и активность.
"""

import secrets
import uuid
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.application.admin.ports import Repository
from app.application.auth.sessions import SessionStore
from app.application.catalog.seal import ExampleMedia, seal_product
from app.application.catalog.service import preview_key_for
from app.application.config import AppConfig
from app.application.generation.catalog import ModelCatalog, selected_model
from app.application.generation.template_runs import spent_today_kopecks
from app.application.photos.attachments import owned_sources
from app.application.photos.storage import ObjectStorage
from app.domain.auth.codes import email_hash
from app.domain.catalog import fields
from app.domain.catalog.contract import Compiled, ContractError, compile_prompt
from app.domain.catalog.entities import Category, Product, Template
from app.domain.catalog.media import fingerprint, maximum_photos, ordered_photos
from app.domain.catalog.recipe import GenerationRecipe
from app.domain.errors import (
    AppError,
    ConflictError,
    NotFoundError,
    RejectedError,
)
from app.domain.generation.entities import OrderVideo, TemplateRun, TemplateRunPhoto
from app.domain.generation.execution import InvalidVideoError
from app.domain.generation.models import VideoModel
from app.domain.generation.photo import image_type
from app.domain.orders.entities import SOURCE_ADMIN, Order, OrderPhoto


class BadCredentialsError(AppError):
    status = 401


def _same(a: str, b: str) -> bool:
    return secrets.compare_digest(a.encode(), b.encode())


def admin_enabled(*, settings: AppConfig) -> bool:
    """Без пароля в настройках админки как будто нет: 404."""
    return bool(settings.admin_password.get_secret_value())


def check_credentials(login: str, password: str, *, settings: AppConfig) -> None:
    s = settings
    if not admin_enabled(settings=settings):
        raise NotFoundError("not_found")
    ok_login = _same(login.strip(), s.admin_login)
    ok_password = _same(password, s.admin_password.get_secret_value())
    if not (ok_login and ok_password):
        raise BadCredentialsError("bad_credentials")


# Черновики Студии


def list_templates(session: Repository) -> list[Template]:
    return session.templates()


def _template(session: Repository, template_id: int, *, lock: bool = False) -> Template:
    d = session.get_template(template_id, with_for_update=lock, populate_existing=lock)
    if d is None:
        raise NotFoundError("not_found")
    return d


def template_kind(d: Template) -> str:
    return "photo" if (d.generation_config or {}).get("kind") == "photo" else "video"


def suitable_models(catalog: ModelCatalog) -> list[VideoModel]:
    """Полный каталог провайдера без моделей, которые не могут делать наши товары."""
    return [m for m in catalog() if m.suitable()]


def recipe_of(
    config: Mapping[str, Any], catalog: ModelCatalog
) -> tuple[GenerationRecipe, VideoModel]:
    """Рецепт черновика целиком и его модель; без модели или режима — ошибка, не подстановка."""
    if not config.get("model"):
        raise RejectedError("model_required")
    recipe = GenerationRecipe.model_validate(dict(config))
    model = selected_model(catalog, recipe.model)
    if not model.suitable() or model.kind != recipe.kind:
        raise RejectedError("video_model_not_allowed")
    if recipe.image_mode not in model.modes():
        raise RejectedError("image_mode_unsupported")
    if model.resolutions and recipe.resolution not in model.resolutions:
        raise RejectedError("model_resolution_invalid")
    if not recipe.audio and not model.silenceable:
        raise RejectedError("model_audio_not_switchable")
    if recipe.reference_video and recipe.image_mode != "references":
        raise RejectedError("reference_video_needs_references")
    return recipe, model


def compile_for(prompt: str, recipe: GenerationRecipe, model: VideoModel) -> Compiled:
    photo = recipe.kind == "photo"
    c = compile_prompt(
        prompt,
        max_photos=model.photo_limit(recipe.image_mode),
        image_mode=recipe.image_mode,
        photo=photo,
    )
    if not photo and c.duration_s not in model.durations:
        raise ContractError(f"{model.name} не делает ролики по {c.duration_s} с")
    return c


def contract_for(
    prompt: str, config: Mapping[str, Any], catalog: ModelCatalog
) -> Compiled | ContractError:
    """Поля покупателя и длительность из промпта для выбранной модели и режима."""
    try:
        recipe, model = recipe_of(config, catalog)
    except RejectedError as error:
        return ContractError(_RECIPE_ERRORS.get(error.code, error.code))
    try:
        return compile_for(prompt, recipe, model)
    except ContractError as error:
        return error


_RECIPE_ERRORS = {
    "model_required": "выберите модель",
    "video_model_not_found": "модели нет в каталоге провайдера",
    "video_model_not_allowed": "эта модель не делает такой товар",
    "image_mode_unsupported": "модель не умеет выбранный способ передать фото",
    "model_resolution_invalid": "у модели нет такого качества",
    "model_audio_not_switchable": "у этой модели звук не выключается",
    "reference_video_needs_references": "ролик-референс — только в режиме референса",
}


def template_contract(d: Template, catalog: ModelCatalog) -> Compiled | ContractError:
    return contract_for(d.prompt, d.generation_config or {}, catalog)


RECIPE_KEYS = ("kind", "model", "image_mode", "resolution", "audio")


def _fill(d: Template, changes: Mapping[str, Any], *, catalog: ModelCatalog) -> None:
    """Рецепт задаётся руками; поля покупателя и длительность — промптом по контракту."""
    config = dict(d.generation_config or {})
    for k, v in changes.items():
        if k in RECIPE_KEYS:
            if v is None:
                config.pop(k, None)
            else:
                config[k] = v
        elif k == "price_rub":
            d.price_kopecks = None if v is None else v * 100
        elif k == "sample_inputs":
            d.sample_inputs = dict(v or {})
        elif k in ("slug", "title", "description", "prompt"):
            setattr(d, k, v)
        else:
            raise RejectedError("field_not_editable")
    compiled = contract_for(d.prompt, config, catalog)
    if isinstance(compiled, Compiled):
        d.fields = compiled.fields or None
        d.duration_s = compiled.duration_s
        keys = {str(f["key"]) for f in compiled.fields if f["type"] != "photo"}
        d.sample_inputs = {k: v for k, v in (d.sample_inputs or {}).items() if k in keys}
    else:
        d.fields = None
    d.generation_config = config
    d.updated_at = datetime.now(UTC)


def create_template(
    session: Repository, data: Mapping[str, Any], *, settings: AppConfig, catalog: ModelCatalog
) -> Template:
    now = datetime.now(UTC)
    d = Template(
        slug="",
        title="",
        description="",
        prompt="",
        duration_s=0,
        price_kopecks=None,
        generation_config={"kind": "video"},
        fields=None,
        sample_inputs=None,
        created_at=now,
        updated_at=now,
    )
    _fill(d, data, catalog=catalog)
    d = session.add_template(d)
    session.commit()
    return d


def update_template(
    session: Repository,
    template_id: int,
    changes: Mapping[str, Any],
    *,
    settings: AppConfig,
    catalog: ModelCatalog,
) -> Template:
    d = _template(session, template_id, lock=True)
    _fill(d, changes, catalog=catalog)
    session.commit()
    return d


def delete_template(session: Repository, template_id: int) -> None:
    d = _template(session, template_id, lock=True)
    if session.template_running(d.id):
        session.rollback()
        raise ConflictError("run_in_progress")
    session.remove_template(d)
    session.commit()


def template_from_product(session: Repository, product_id: int) -> Template:
    """Новый вариант готового шаблона — новый черновик с его настройками."""
    s = product(session, product_id)
    now = datetime.now(UTC)
    inputs = s.example_snapshot.get("inputs")
    source = s.example_snapshot.get("source_prompt")
    d = Template(
        slug=s.slug,
        title=s.title,
        description=s.description,
        # Промт по контракту; у старых видео его нет — тогда собранный промт как есть.
        prompt=source if isinstance(source, str) else s.prompt,
        duration_s=s.duration_s,
        price_kopecks=s.price_kopecks,
        generation_config=dict(s.generation_config),
        fields=s.fields,
        sample_inputs=dict(inputs) if isinstance(inputs, dict) else None,
        created_at=now,
        updated_at=now,
    )
    d = session.add_template(d)
    session.commit()
    return d


def preview_prompt(
    session: Repository, template_id: int, *, settings: AppConfig, catalog: ModelCatalog
) -> fields.Rendered:
    """Какой промпт уйдёт в генерацию с данными примера из черновика."""
    d = _template(session, template_id)
    c = template_contract(d, catalog)
    if isinstance(c, ContractError):
        raise c
    return fields.render(c.prompt, c.fields, d.sample_inputs or {})


# Готовые шаблоны


def list_products(session: Repository) -> list[Product]:
    return session.products()


def orders_count(session: Repository) -> dict[int, int]:
    return session.order_counts()


def product(session: Repository, product_id: int) -> Product:
    s = session.get_product(product_id)
    if s is None:
        raise NotFoundError("not_found")
    return s


def start_product_check(
    session: Repository,
    *,
    product_id: int,
    photo_inputs: dict[str, list[uuid.UUID]],
    inputs: dict[str, str] | None,
    request_id: uuid.UUID,
    draft: str | None,
    user_id: uuid.UUID | None,
    model_catalog: ModelCatalog,
    settings: AppConfig,
) -> Order:
    """Запустить товар как у покупателя, без платежа Robokassa.

    Заказ помечается источником admin, сумма 0, чек не выставляется.
    Генерация идёт тем же конвейером и оплачивается у провайдера модели.
    Работает и для выключенного товара без категории.
    """
    existing = session.get_order(request_id)
    if existing is not None:
        if existing.source != SOURCE_ADMIN or existing.product_id != product_id:
            raise ConflictError("run_request_conflict")
        session.commit()
        return existing
    s = product(session, product_id)
    bindings = ordered_photos(s.fields, photo_inputs)
    photos = owned_sources(session, bindings, draft=draft, user_id=user_id)
    recipe = GenerationRecipe.model_validate(s.generation_config)
    selected_model(model_catalog, recipe.model).check(
        duration_s=s.duration_s,
        resolution=recipe.resolution,
        image_mode=recipe.image_mode,
        photo_count=len(bindings),
        reference_video=recipe.reference_video is not None,
        audio=recipe.audio,
    )
    rendered = fields.render(s.prompt, s.fields, inputs or {})
    now = datetime.now(UTC)
    snapshot = {
        "slug": s.slug,
        "title": s.title,
        "fields": deepcopy(s.fields or []),
        "generation": recipe.model_dump(),
        "media_version": 1,
        "photos": [[key, str(identifier)] for key, identifier in bindings],
    }
    order = Order(
        id=request_id,
        draft_token_hash=photos[0].draft_token_hash if photos else "admin",
        user_id=None,
        photo_id=bindings[0][1] if bindings else None,
        media_fingerprint=fingerprint(bindings) if bindings else None,
        product_id=s.id,
        product_title=s.title,
        product_slug=s.slug,
        duration_s=s.duration_s,
        prompt=rendered.prompt,
        recipe_snapshot=snapshot,
        inputs=[list(d) for d in rendered.details] if rendered.details else None,
        amount_kopecks=0,
        currency="RUB",
        status="generating",
        created_at=now,
        paid_at=now,
        share_token=secrets.token_urlsafe(24),
        source=SOURCE_ADMIN,
    )
    order = session.add_order(order)
    session.flush()
    for position, (key, identifier) in enumerate(bindings):
        session.add_orderphoto(
            OrderPhoto(order_id=order.id, position=position, field_key=key, photo_id=identifier)
        )
    session.add_generation(
        OrderVideo(
            id=uuid.uuid4(),
            order_id=order.id,
            provider=settings.generation_provider,
            model=recipe.model,
            resolution=recipe.resolution,
            status="queued",
        )
    )
    session.commit()
    return order


def update_product(session: Repository, product_id: int, changes: Mapping[str, Any]) -> Product:
    """Только витринные поля; рецепт и видео не меняются."""
    s = product(session, product_id)
    for k, v in changes.items():
        if k == "price_rub":
            s.price_kopecks = v * 100
        elif k == "category_id":
            _assign_category(session, s, v)
        else:
            setattr(s, k, v)
    session.commit()
    return s


def delete_product(session: Repository, storage: ObjectStorage, product_id: int) -> None:
    """Удаляет видео витрины с файлами. Заказы остаются: у них своё название и ролик."""
    s = product(session, product_id)
    video, poster = s.example_video_s3_key, s.poster_s3_key
    session.delete_product(s)
    session.commit()
    storage.delete(video)
    storage.delete(poster)
    storage.delete(preview_key_for(poster))


# Генерации Студии


@dataclass(frozen=True)
class TemplateRunState:
    provider: str
    spent_today_kopecks: int
    runs: list[TemplateRun]


def template_run_state(session: Repository, *, settings: AppConfig) -> TemplateRunState:
    s = settings
    return TemplateRunState(
        s.generation_provider,
        spent_today_kopecks(session),
        list(session.recent_admin_runs()),
    )


EXAMPLE_MAX_BYTES = 200 * 1024 * 1024


def _require_complete(
    d: Template, catalog: ModelCatalog
) -> tuple[GenerationRecipe, VideoModel, Compiled]:
    """Карточка товара должна быть полной, прежде чем из неё делать готовый товар."""
    if not d.slug:
        raise RejectedError("slug_required")
    if not d.title.strip():
        raise RejectedError("title_required")
    if not d.description.strip():
        raise RejectedError("description_required")
    if d.price_kopecks is None:
        raise RejectedError("price_required")
    if not d.prompt.strip():
        raise RejectedError("prompt_required")
    recipe, model = recipe_of(d.generation_config or {}, catalog)
    compiled = compile_for(d.prompt, recipe, model)
    model.check(
        duration_s=compiled.duration_s,
        resolution=recipe.resolution,
        image_mode=recipe.image_mode,
        photo_count=maximum_photos(compiled.fields),
        reference_video=recipe.reference_video is not None,
        audio=recipe.audio,
    )
    return recipe, model, compiled


def publish_uploaded_example(
    session: Repository,
    template_id: int,
    data: bytes,
    *,
    catalog: ModelCatalog,
    media: ExampleMedia,
) -> Product:
    """Создаёт выключенный товар из загруженного примера и удаляет шаблон."""
    d = _template(session, template_id, lock=True)
    if session.template_running(d.id):
        session.rollback()
        raise ConflictError("run_in_progress")
    if not data:
        raise RejectedError("example_required")
    if len(data) > EXAMPLE_MAX_BYTES:
        raise RejectedError("example_too_large")
    recipe, _model, compiled = _require_complete(d, catalog)
    kind = image_type(data)
    if recipe.kind == "photo":
        if kind is None:
            raise RejectedError("example_not_an_image")
    else:
        if kind is not None or media.probe_duration is None:
            raise RejectedError("example_not_a_video")
        try:
            media.probe_duration(data)
        except InvalidVideoError as error:
            raise RejectedError("example_not_a_video") from error
    assert d.price_kopecks is not None
    product = seal_product(
        session,
        slug=d.slug,
        title=d.title,
        description=d.description,
        prompt=compiled.prompt,
        price_kopecks=d.price_kopecks,
        generation=recipe.model_dump(),
        fields=compiled.fields,
        duration_s=compiled.duration_s,
        data=data,
        snapshot={
            "source": "uploaded",
            "model": recipe.model,
            "resolution": recipe.resolution,
            "prompt": compiled.prompt,
            "inputs": dict(d.sample_inputs or {}),
            "source_prompt": d.prompt,
        },
        media=media,
    )
    session.remove_template(d)
    session.commit()
    return product


def create_run(
    session: Repository,
    *,
    template_id: int,
    photo_inputs: dict[str, list[uuid.UUID]],
    draft: str | None,
    user_id: uuid.UUID | None,
    request_id: uuid.UUID,
    model_catalog: ModelCatalog,
    settings: AppConfig,
) -> TemplateRun:
    """Генерация по шаблону: всё, что в нём сейчас, фиксируется в снимке прогона.

    По одному шаблону идёт не больше одной генерации за раз.
    """
    s = settings
    d = _template(session, template_id, lock=True)
    previous = session.get_templaterun(request_id)
    if previous is not None:
        if previous.template_id != template_id:
            raise ConflictError("run_request_conflict")
        session.commit()
        return previous
    if session.template_running(d.id):
        # Одна генерация на шаблон за раз: двойной клик не стоит денег дважды.
        session.rollback()
        raise ConflictError("run_in_progress")
    recipe, _model, c = _require_complete(d, model_catalog)
    inputs = dict(d.sample_inputs or {})
    rendered = fields.render(c.prompt, c.fields, inputs)
    bindings = ordered_photos(c.fields, photo_inputs)
    owned_sources(session, bindings, draft=draft, user_id=user_id)
    run = TemplateRun(
        id=request_id,
        template_id=d.id,
        product_id=None,
        created_by=None,
        prompt=rendered.prompt,
        duration_s=c.duration_s,
        provider=s.generation_provider,
        model=recipe.model,
        resolution=recipe.resolution,
        recipe_snapshot={
            "template": {
                "slug": d.slug,
                "title": d.title,
                "description": d.description,
                "prompt": c.prompt,
                "source_prompt": d.prompt,
                "price_kopecks": d.price_kopecks,
            },
            "generation": recipe.model_dump(),
            "inputs": inputs,
            "media_version": 1,
            "fields": c.fields,
            "photos": [[key, str(identifier)] for key, identifier in bindings],
        },
        status="queued",
        frame_s3_key=None,
        created_at=datetime.now(UTC),
    )
    run = session.add_templaterun(run)
    session.flush()
    for position, (key, identifier) in enumerate(bindings):
        session.add_templaterunphoto(
            TemplateRunPhoto(run_id=run.id, position=position, field_key=key, photo_id=identifier)
        )
    session.commit()
    return run


def get_run(session: Repository, run_id: uuid.UUID) -> TemplateRun:
    run = session.get_templaterun(run_id)
    if run is None:
        raise NotFoundError("not_found")
    return run


_ACTIVE_RUN = frozenset({"queued", "submitting", "submission_unknown", "running"})


def delete_run(session: Repository, storage: ObjectStorage, run_id: uuid.UUID) -> None:
    """Удаляет прогон и его файлы. Шаблон и фото примера не трогает."""
    run = session.get_templaterun(run_id, with_for_update=True, populate_existing=True)
    if run is None:
        raise NotFoundError("not_found")
    if run.status in _ACTIVE_RUN:
        session.rollback()
        raise ConflictError("run_in_progress")
    if run.product_id is not None:
        session.rollback()
        raise ConflictError("run_has_product")
    frame, video = run.frame_s3_key, run.video_s3_key
    session.delete_templaterun(run)
    session.commit()
    if frame:
        storage.delete(frame)
    if video:
        storage.delete(video)


def run_video_key(session: Repository, run_id: uuid.UUID) -> str:
    run = get_run(session, run_id)
    if run.video_s3_key is None:
        raise NotFoundError("not_found")
    return run.video_s3_key


def run_preview_key(session: Repository, run: TemplateRun) -> str | None:
    if run.source_purged:
        return None
    if run.frame_s3_key:
        return run.frame_s3_key
    for _, identifier in session.run_bindings(run.id):
        photo = session.get_photo(identifier)
        if photo is not None and photo.status != "purged":
            return photo.s3_key
    return None


def product_kind(product: Product) -> str:
    return "photo" if (product.generation_config or {}).get("kind") == "photo" else "video"


def _category_kind(value: object) -> str:
    kind = str(value or "")
    if kind not in {"video", "photo"}:
        raise RejectedError("invalid_category_kind")
    return kind


def _assign_category(session: Repository, product: Product, category_id: object) -> None:
    if category_id is None:
        product.category_id = None
        return
    record = session.get_category(int(str(category_id)))
    if record is None:
        raise NotFoundError("category_not_found")
    if record.kind != product_kind(product):
        raise ConflictError("category_kind_mismatch")
    product.category_id = record.id


def list_categories(session: Repository) -> list[Category]:
    return session.categories()


def _category(session: Repository, category_id: int, *, lock: bool = False) -> Category:
    record = session.get_category(category_id, with_for_update=lock, populate_existing=lock)
    if record is None:
        raise NotFoundError("category_not_found")
    return record


def _unique_slug(session: Repository, slug: str, *, exclude_id: int | None = None) -> None:
    if session.category_by_slug(slug, exclude_id=exclude_id) is not None:
        raise ConflictError("slug_taken")


def create_category(session: Repository, data: Mapping[str, Any]) -> Category:
    slug = str(data["slug"])
    _unique_slug(session, slug)
    record = session.add_category(
        Category(
            name=str(data["name"]),
            slug=slug,
            kind=_category_kind(data.get("kind")),
            sort_order=int(data.get("sort_order") or 0),
            created_at=datetime.now(UTC),
        )
    )
    session.commit()
    return record


def update_category(session: Repository, category_id: int, changes: Mapping[str, Any]) -> Category:
    record = _category(session, category_id, lock=True)
    if "slug" in changes:
        _unique_slug(session, str(changes["slug"]), exclude_id=record.id)
    if "kind" in changes:
        changes = {**changes, "kind": _category_kind(changes["kind"])}
        if changes["kind"] != record.kind and session.category_product_count(record.id):
            session.rollback()
            raise ConflictError("category_kind_mismatch")
    for key, value in changes.items():
        setattr(record, key, value)
    session.commit()
    return record


def delete_category(session: Repository, category_id: int) -> None:
    record = _category(session, category_id, lock=True)
    if session.category_product_count(record.id):
        session.rollback()
        raise ConflictError("category_in_use")
    session.remove_category(record)
    session.commit()


def delete_user(
    session: Repository,
    storage: ObjectStorage,
    sessions: SessionStore,
    user_id: uuid.UUID,
    *,
    secret: bytes,
) -> None:
    user = session.get_user(user_id)
    if user is None:
        raise NotFoundError("user_not_found")
    digest = email_hash(user.email, secret=secret)
    keys = session.purge_user(user_id)
    session.delete_login_challenges(digest)
    session.commit()
    for key in keys:
        storage.delete(key)
    sessions.delete_all(user_id)


def delete_payment(session: Repository, storage: ObjectStorage, payment_id: uuid.UUID) -> None:
    if session.get_payment(payment_id) is None:
        raise NotFoundError("payment_not_found")
    keys = session.purge_payment(payment_id)
    session.commit()
    for key in keys:
        storage.delete(key)
