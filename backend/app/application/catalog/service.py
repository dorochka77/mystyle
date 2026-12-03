"""Public catalog admission and media availability, independent of HTTP."""

from app.application.catalog.ports import ProductRepo
from app.domain.catalog.entities import Product
from app.domain.errors import NotFoundError


def active(repo: ProductRepo, slug: str) -> Product:
    product = repo.get_active(slug)
    if product is None:
        raise NotFoundError("product_not_found")
    return product


def poster_key(repo: ProductRepo, slug: str) -> str:
    return active(repo, slug).poster_s3_key


# Меняем при смене формата или параметров: старые превью пересоберутся, браузеры не возьмут кеш.
PREVIEW_VERSION = "8s-mp4"


def preview_key_for(poster: str) -> str:
    """Тихое превью лежит рядом с кадром: posters/x.jpg → previews/x-8s-mp4.mp4."""
    name = poster.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return f"previews/{name}-{PREVIEW_VERSION}.mp4"


def preview_key(repo: ProductRepo, slug: str) -> str:
    return preview_key_for(active(repo, slug).poster_s3_key)


def example_key(repo: ProductRepo, slug: str) -> str:
    return active(repo, slug).example_video_s3_key
