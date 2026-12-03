"""Публичный каталог. Промпты и внутренние поля наружу не уходят."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Response
from pydantic import BaseModel

from app.api.deps import SettingsDep, get_storage
from app.api.deps import get_catalog_repo as get_repo
from app.api.photos.media import public_file, redirect_to
from app.application.catalog.ports import ProductRepo
from app.application.catalog.service import (
    active,
    example_key,
    poster_key,
    preview_key,
    preview_key_for,
)
from app.application.photos.storage import ObjectStorage
from app.domain.catalog.entities import Product
from app.domain.catalog.fields import ChoiceField, DateField, PhotoField, TextField, parse
from app.domain.razbor.entities import RAZBOR_SLUG

router = APIRouter(tags=["catalog"])


class FieldOut(BaseModel):
    """Публичная схема формы; внутренние значения вариантов выбора не выдаются."""

    type: str
    key: str
    label: str
    required: bool
    help_text: str
    options: list[str] = []
    count: int = 0
    group: bool = False
    max_len: int = 0
    min_len: int = 0
    multiline: bool = False
    default: str = ""
    placeholder: str = ""
    min_date: str | None = None
    max_date: str | None = None

    @classmethod
    def of(cls, field: ChoiceField | TextField | DateField | PhotoField) -> "FieldOut":
        output = cls(
            type=field.type,
            key=field.key,
            label=field.label,
            required=field.required,
            help_text=field.help_text,
        )
        if isinstance(field, PhotoField):
            output.count = field.count
            output.group = field.group
        elif isinstance(field, ChoiceField):
            output.options = [option.label for option in field.options]
        elif isinstance(field, DateField):
            output.min_date = field.min_date.isoformat() if field.min_date else None
            output.max_date = field.max_date.isoformat() if field.max_date else None
        else:
            output.max_len = field.max_len
            output.min_len = field.min_len
            output.multiline = field.multiline
            output.default = field.default
            output.placeholder = field.placeholder
        return output


class ProductOut(BaseModel):
    slug: str
    title: str
    description: str
    duration_s: int
    price_rub: int
    # Превью — кадр из видео-примера; само видео — результат генерации шаблона.
    poster_url: str
    # Короткое тихое превью ролика для каталога; если его ещё нет — отдаём кадр.
    preview_url: str
    example_url: str
    fields: list[FieldOut] = []
    # video — ролик, photo — картинка; это таблетка у названия, не рубрика каталога.
    kind: Literal["video", "photo"] = "video"
    category_slug: str
    category_name: str
    category_sort_order: int
    # Пробный режим стенда: разбор запускается без входа и оплаты.
    free: bool = False

    @classmethod
    def of(cls, s: Product, free: bool = False) -> "ProductOut":
        category = getattr(s, "category", None)
        return cls(
            kind="photo" if (s.generation_config or {}).get("kind") == "photo" else "video",
            slug=s.slug,
            title=s.title,
            description=s.description,
            duration_s=s.duration_s,
            price_rub=s.price_kopecks // 100,
            category_slug=category.slug if category is not None else "",
            category_name=category.name if category is not None else "",
            category_sort_order=category.sort_order if category is not None else 0,
            poster_url=f"/api/products/{s.slug}/poster?v={s.poster_s3_key.rsplit('/', 1)[-1]}",
            preview_url=(
                f"/api/products/{s.slug}/preview"
                f"?v={preview_key_for(s.poster_s3_key).rsplit('/', 1)[-1]}"
            ),
            example_url=(
                f"/api/products/{s.slug}/example?v={s.example_video_s3_key.rsplit('/', 1)[-1]}"
            ),
            fields=[FieldOut.of(f) for f in parse(s.fields)],
            free=free,
        )


Repo = Annotated[ProductRepo, Depends(get_repo)]
Storage = Annotated[ObjectStorage, Depends(get_storage)]
Slug = Annotated[str, Path(pattern=r"^[a-z0-9-]{1,64}$")]


@router.get("/products")
def list_products(repo: Repo, settings: SettingsDep) -> list[ProductOut]:
    return [
        ProductOut.of(s, settings.free_razbor and s.slug == RAZBOR_SLUG) for s in repo.list_active()
    ]


@router.get("/products/{slug}")
def get_product(slug: Slug, repo: Repo, settings: SettingsDep) -> ProductOut:
    return ProductOut.of(active(repo, slug), settings.free_razbor and slug == RAZBOR_SLUG)


@router.get("/products/{slug}/poster")
def product_poster(slug: Slug, repo: Repo, storage: Storage) -> Response:
    return public_file(storage, poster_key(repo, slug))


@router.get("/products/{slug}/preview")
def product_preview(slug: Slug, repo: Repo, storage: Storage) -> Response:
    key = preview_key(repo, slug)
    return public_file(storage, key if storage.exists(key) else poster_key(repo, slug))


@router.get("/products/{slug}/example")
def product_example(slug: Slug, repo: Repo, storage: Storage) -> Response:
    return redirect_to(storage, example_key(repo, slug))
