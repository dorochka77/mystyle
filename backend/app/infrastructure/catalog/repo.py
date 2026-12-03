"""Чтение каталога: опубликованные товары с категорией витрины."""

from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import Session, joinedload

from app.domain.catalog.entities import Product as ProductRecord
from app.infrastructure.persistence.models import Category, Product


def on_sale() -> tuple[ColumnElement[bool], ...]:
    """На витрине только включённый товар с назначенной категорией."""
    return (Product.is_active.is_(True), Product.category_id.is_not(None))


class SqlProductRepo:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_active(self) -> list[ProductRecord]:
        stmt = (
            select(Product)
            .join(Category, Product.category_id == Category.id)
            .options(joinedload(Product.category))
            .where(*on_sale())
            .order_by(Category.sort_order, Category.id, Product.sort_order, Product.id)
        )
        return list(self._session.scalars(stmt).unique())

    def get_active(self, slug: str) -> ProductRecord | None:
        stmt = (
            select(Product)
            .options(joinedload(Product.category))
            .where(Product.slug == slug, *on_sale())
        )
        return self._session.scalars(stmt).first()
