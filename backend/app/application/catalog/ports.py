"""Published-catalog read contract."""

from typing import Protocol

from app.domain.catalog.entities import Product


class ProductRepo(Protocol):
    def list_active(self) -> list[Product]: ...
    def get_active(self, slug: str) -> Product | None: ...
