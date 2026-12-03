from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.catalog.routes import get_repo
from app.infrastructure.persistence.models import Product
from main import create_app
from tests.fakes import template

MEMORIES = SimpleNamespace(id=1, name="Воспоминания", slug="memories", sort_order=1)


def product(
    slug: str,
    order: int,
    active: bool = True,
    price: int = 39000,
    category: object | None = MEMORIES,
) -> Product:
    item = template(
        id=order,
        slug=slug,
        title=slug.title(),
        description="",
        prompt="SECRET PROMPT",
        duration_s=10,
        price_kopecks=price,
        sort_order=order,
        is_active=active,
        fields=None,
        category_id=getattr(category, "id", None),
    )
    item.category = category
    return item


class FakeRepo:
    def __init__(self, items: list[Product]) -> None:
        self.items = items

    def list_active(self) -> list[Product]:
        return sorted(
            (s for s in self.items if s.is_active and s.category_id is not None),
            key=lambda s: (s.category.sort_order if s.category is not None else 0, s.sort_order),
        )

    def get_active(self, slug: str) -> Product | None:
        return next(
            (s for s in self.items if s.slug == slug and s.is_active and s.category_id is not None),
            None,
        )


def client(items: list[Product]) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_repo] = lambda: FakeRepo(items)
    return TestClient(app)


RAIN = {
    "slug": "rain",
    "title": "Rain",
    "description": "",
    "duration_s": 10,
    "price_rub": 390,
    "poster_url": "/api/products/rain/poster?v=rain.jpg",
    "example_url": "/api/products/rain/example?v=rain.mp4",
    "preview_url": "/api/products/rain/preview?v=rain-8s-mp4.mp4",
    "fields": [],
    "kind": "video",
    "category_slug": "memories",
    "category_name": "Воспоминания",
    "category_sort_order": 1,
    "free": False,
}


def test_list_returns_active_in_order_without_prompt() -> None:
    c = client([product("noir", 2), product("rain", 1), product("off", 3, active=False)])
    body = c.get("/api/products").json()
    assert [s["slug"] for s in body] == ["rain", "noir"]
    assert body[0] == RAIN
    assert "SECRET" not in c.get("/api/products").text


def test_get_one_and_404_for_inactive_or_missing() -> None:
    c = client([product("rain", 1), product("off", 2, active=False)])
    assert c.get("/api/products/rain").json() == RAIN
    assert c.get("/api/products/off").status_code == 404
    assert c.get("/api/products/nope").status_code == 404


def test_slug_validation_rejects_garbage() -> None:
    c = client([])
    assert c.get("/api/products/..%2Fetc").status_code in (404, 422)
    assert c.get("/api/products/BAD_SLUG").status_code == 422


def test_prototype_price_options_are_not_in_runtime_schema() -> None:
    from app.infrastructure.persistence.session import Base

    assert "video_options" not in Base.metadata.tables


def test_list_hides_uncategorized_even_if_active() -> None:
    c = client([product("rain", 1), product("loose", 2, category=None)])
    assert [s["slug"] for s in c.get("/api/products").json()] == ["rain"]
    assert c.get("/api/products/loose").status_code == 404


def test_catalog_preview_is_cached_and_falls_back_to_poster() -> None:
    from app.api.deps import get_storage
    from app.application.catalog.service import preview_key_for
    from app.infrastructure.photos.s3 import MemoryStorage

    items = [product("rain", 1)]
    storage = MemoryStorage()
    poster = items[0].poster_s3_key
    storage.put(poster, b"jpeg-bytes", "image/jpeg")
    storage.put(items[0].example_video_s3_key, b"full-mp4", "video/mp4")
    app = create_app()
    app.dependency_overrides[get_repo] = lambda: FakeRepo(items)
    app.dependency_overrides[get_storage] = lambda: storage
    c = TestClient(app)

    fallback = c.get("/api/products/rain/preview")
    assert fallback.status_code == 200
    assert fallback.content == b"jpeg-bytes"
    assert fallback.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert fallback.headers["content-type"].startswith("image/jpeg")

    storage.put(preview_key_for(poster), b"preview-mp4", "video/mp4")
    preview = c.get("/api/products/rain/preview")
    assert preview.content == b"preview-mp4"
    assert preview.headers["content-type"].startswith("video/mp4")
    assert preview.headers["cache-control"] == "public, max-age=31536000, immutable"

    poster_r = c.get("/api/products/rain/poster")
    assert poster_r.content == b"jpeg-bytes"
    assert poster_r.headers["cache-control"] == "public, max-age=31536000, immutable"

    example = c.get("/api/products/rain/example", follow_redirects=False)
    assert example.status_code == 302
    assert "no-store" in example.headers["cache-control"]
