"""Concrete SQL queries; transaction decisions stay in application use cases."""

import uuid
from datetime import datetime

from sqlalchemy import delete, func, select, update

from app.domain.auth.entities import User as UserRecord
from app.domain.catalog.entities import Category as CategoryRecord
from app.domain.catalog.entities import Product as ProductRecord
from app.domain.catalog.entities import Template as TemplateRecord
from app.domain.generation.entities import TemplateRun as TemplateRunRecord
from app.domain.generation.entities import TemplateRunPhoto as TemplateRunPhotoRecord
from app.domain.payments.entities import PaymentAttempt as PaymentAttemptRecord
from app.domain.photos.entities import Photo as PhotoRecord
from app.infrastructure.persistence.models import (
    Category,
    Consent,
    LoginChallenge,
    NpdReceipt,
    Order,
    OrderPhoto,
    OrderVideo,
    PaymentAttempt,
    Photo,
    Product,
    Refund,
    Template,
    TemplateRun,
    TemplateRunPhoto,
    User,
)
from app.infrastructure.photos.repo import SqlPhotoSources


class SqlRepository(SqlPhotoSources):
    def products(self) -> list[ProductRecord]:
        return list(self.session.scalars(select(Product).order_by(Product.sort_order, Product.id)))

    def order_counts(self) -> dict[int, int]:
        rows = self.session.execute(
            select(Order.product_id, func.count())
            .where(Order.product_id.is_not(None), Order.source != "admin")
            .group_by(Order.product_id)
        )
        return {sid: n for sid, n in rows if sid is not None}

    def delete_product(self, record: ProductRecord) -> None:
        # Явно, а не только внешним ключом: заказы и прогоны переживают удаление шаблона.
        for model in (Order, TemplateRun):
            self.session.execute(
                update(model).where(model.product_id == record.id).values(product_id=None)
            )
        self.session.delete(record)

    def templates(self) -> list[TemplateRecord]:
        return list(self.session.scalars(select(Template).order_by(Template.updated_at.desc())))

    def get_template(
        self, identifier: int, *, with_for_update: bool = False, populate_existing: bool = False
    ) -> TemplateRecord | None:
        return self.session.get(
            Template,
            identifier,
            with_for_update=with_for_update,
            populate_existing=populate_existing,
        )

    def add_template(self, record: TemplateRecord) -> TemplateRecord:
        return self._persist(record, Template)

    def remove_template(self, record: TemplateRecord) -> None:
        self.session.execute(
            update(TemplateRun).where(TemplateRun.template_id == record.id).values(template_id=None)
        )
        self.session.delete(record)

    def template_running(self, template_id: int) -> bool:
        return (
            self.session.scalar(
                select(TemplateRun.id).where(
                    TemplateRun.template_id == template_id,
                    TemplateRun.status.in_(("queued", "submitting", "running")),
                )
            )
            is not None
        )

    def recent_admin_runs(self) -> list[TemplateRunRecord]:
        return list(
            self.session.scalars(
                select(TemplateRun).order_by(TemplateRun.created_at.desc()).limit(50)
            )
        )

    def template_run_cost_since(self, start: datetime) -> int | None:
        return self.session.scalar(
            select(func.coalesce(func.sum(TemplateRun.cost_kopecks), 0)).where(
                TemplateRun.created_at >= start
            )
        )

    def get_templaterun(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> TemplateRunRecord | None:
        return self.session.get(
            TemplateRun,
            identifier,
            with_for_update=with_for_update,
            populate_existing=populate_existing,
        )

    def delete_templaterun(self, record: TemplateRunRecord) -> None:
        self.session.execute(delete(TemplateRunPhoto).where(TemplateRunPhoto.run_id == record.id))
        self.session.delete(record)

    def get_product(
        self, identifier: int, *, with_for_update: bool = False, populate_existing: bool = False
    ) -> ProductRecord | None:
        return self.session.get(
            Product,
            identifier,
            with_for_update=with_for_update,
            populate_existing=populate_existing,
        )

    def slug_taken(self, slug: str) -> bool:
        return self.session.scalar(select(Product.id).where(Product.slug == slug)) is not None

    def add_product(self, record: ProductRecord) -> ProductRecord:
        return self._persist(record, Product)

    def get_order(self, identifier: uuid.UUID) -> Order | None:
        return self.session.get(Order, identifier)

    def add_order(self, record: Order) -> Order:
        return self._persist(record, Order)

    def add_orderphoto(self, record: OrderPhoto) -> OrderPhoto:
        return self._persist(record, OrderPhoto)

    def add_generation(self, record: OrderVideo) -> OrderVideo:
        return self._persist(record, OrderVideo)

    def get_photo(
        self,
        identifier: uuid.UUID,
        *,
        with_for_update: bool = False,
        populate_existing: bool = False,
    ) -> PhotoRecord | None:
        return self.session.get(
            Photo, identifier, with_for_update=with_for_update, populate_existing=populate_existing
        )

    def add_templaterun(self, record: TemplateRunRecord) -> TemplateRunRecord:
        return self._persist(record, TemplateRun)

    def add_templaterunphoto(self, record: TemplateRunPhotoRecord) -> TemplateRunPhotoRecord:
        return self._persist(record, TemplateRunPhoto)

    def categories(self) -> list[CategoryRecord]:
        return list(
            self.session.scalars(select(Category).order_by(Category.sort_order, Category.id))
        )

    def get_category(
        self, identifier: int, *, with_for_update: bool = False, populate_existing: bool = False
    ) -> CategoryRecord | None:
        return self.session.get(
            Category,
            identifier,
            with_for_update=with_for_update,
            populate_existing=populate_existing,
        )

    def category_by_slug(
        self, slug: str, *, exclude_id: int | None = None
    ) -> CategoryRecord | None:
        stmt = select(Category).where(Category.slug == slug)
        if exclude_id is not None:
            stmt = stmt.where(Category.id != exclude_id)
        return self.session.scalars(stmt).first()

    def add_category(self, record: CategoryRecord) -> CategoryRecord:
        return self._persist(record, Category)

    def category_product_count(self, category_id: int) -> int:
        return (
            self.session.scalar(
                select(func.count()).select_from(Product).where(Product.category_id == category_id)
            )
            or 0
        )

    def remove_category(self, record: CategoryRecord) -> None:
        self.session.delete(record)

    def get_user(self, identifier: uuid.UUID) -> UserRecord | None:
        return self.session.get(User, identifier)

    def get_payment(self, identifier: uuid.UUID) -> PaymentAttemptRecord | None:
        return self.session.get(PaymentAttempt, identifier)

    def _purge_orders(self, orders: list[Order]) -> list[str]:
        keys: list[str] = []
        for order in orders:
            videos = list(
                self.session.scalars(select(OrderVideo).where(OrderVideo.order_id == order.id))
            )
            keys.extend(key for video in videos if (key := video.video_s3_key))
            self.session.execute(delete(NpdReceipt).where(NpdReceipt.order_id == order.id))
            self.session.execute(delete(Refund).where(Refund.order_id == order.id))
            self.session.execute(delete(PaymentAttempt).where(PaymentAttempt.order_id == order.id))
            self.session.execute(delete(OrderVideo).where(OrderVideo.order_id == order.id))
            self.session.execute(delete(OrderPhoto).where(OrderPhoto.order_id == order.id))
            order.photo_id = None
            self.session.delete(order)
        return keys

    def purge_user(self, user_id: uuid.UUID) -> list[str]:
        orders = list(self.session.scalars(select(Order).where(Order.user_id == user_id)))
        keys = self._purge_orders(orders)
        photos = list(self.session.scalars(select(Photo).where(Photo.user_id == user_id)))
        photo_ids = [photo.id for photo in photos]
        if photo_ids:
            self.session.execute(
                delete(TemplateRunPhoto).where(TemplateRunPhoto.photo_id.in_(photo_ids))
            )
            keys.extend(key for photo in photos if (key := photo.s3_key))
            for photo in photos:
                self.session.delete(photo)
        self.session.execute(
            update(TemplateRun).where(TemplateRun.created_by == user_id).values(created_by=None)
        )
        self.session.execute(delete(Consent).where(Consent.user_id == user_id))
        user = self.session.get(User, user_id)
        if user is not None:
            self.session.delete(user)
        return keys

    def purge_payment(self, payment_id: uuid.UUID) -> list[str]:
        payment = self.session.get(PaymentAttempt, payment_id)
        if payment is None:
            return []
        order = self.session.get(Order, payment.order_id)
        if order is None:
            self.session.delete(payment)
            return []
        return self._purge_orders([order])

    def delete_login_challenges(self, email_hash: str) -> None:
        self.session.execute(delete(LoginChallenge).where(LoginChallenge.email_hash == email_hash))
