"""SQL-проекции отчётности. Суммы — целые копейки, без расчётов через float."""

import uuid
from datetime import datetime
from typing import Any
from typing import cast as type_cast

from sqlalchemy import ColumnElement, Select, String, and_, cast, func, or_, select, true
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.application.generation.service import is_photo
from app.domain.reporting.projections import (
    GenerationDetail,
    GenerationRow,
    Page,
    PaymentRow,
    Summary,
    UserOrderRow,
    UserRow,
    photo_labels,
)
from app.infrastructure.persistence.models import (
    NpdReceipt,
    Order,
    OrderPhoto,
    OrderVideo,
    PaymentAttempt,
    Photo,
    Product,
    Refund,
    TemplateRun,
    User,
)


class SqlReportingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def summary(
        self, since: datetime | None = None, money_since: datetime | None = None
    ) -> Summary:
        """Показатели за период: всё, что создано начиная с since (None — за всё время).

        Деньги (оплаты, возвраты, расходы) дополнительно не раньше money_since.
        """
        s = self.session

        def after(column: InstrumentedAttribute[datetime]) -> ColumnElement[bool]:
            return column >= since if since is not None else true()

        def paid_after(column: InstrumentedAttribute[datetime]) -> ColumnElement[bool]:
            if money_since is None:
                return after(column)
            return and_(after(column), column >= money_since)

        states = dict(
            s.execute(
                select(Order.status, func.count())
                .where(after(Order.created_at), Order.source != "admin")
                .group_by(Order.status)
            ).all()
        )
        revenue = s.execute(
            select(func.count(), func.coalesce(func.sum(PaymentAttempt.amount_kopecks), 0)).where(
                PaymentAttempt.status == "succeeded", paid_after(PaymentAttempt.created_at)
            )
        ).one()
        refunds = (
            s.scalar(
                select(func.coalesce(func.sum(Refund.amount_kopecks), 0)).where(
                    Refund.status == "succeeded", paid_after(Refund.created_at)
                )
            )
            or 0
        )
        customer_costs = (
            s.scalar(
                select(func.coalesce(func.sum(OrderVideo.cost_kopecks), 0)).where(
                    paid_after(OrderVideo.created_at)
                )
            )
            or 0
        )
        example_costs = (
            s.scalar(
                select(func.coalesce(func.sum(TemplateRun.cost_kopecks), 0)).where(
                    paid_after(TemplateRun.created_at)
                )
            )
            or 0
        )
        unreported = (
            s.scalar(
                select(func.count())
                .select_from(OrderVideo)
                .where(
                    OrderVideo.status.in_(("running", "succeeded", "failed", "submission_unknown")),
                    OrderVideo.cost_kopecks == 0,
                    after(OrderVideo.created_at),
                )
            )
            or 0
        )
        return Summary(
            users=s.scalar(select(func.count()).select_from(User).where(after(User.created_at)))
            or 0,
            payments_succeeded=int(revenue[0]),
            revenue_kopecks=int(revenue[1]),
            refunds_kopecks=int(refunds),
            fulfilled=states.get("fulfilled", 0),
            processing=states.get("paid", 0) + states.get("generating", 0),
            failed=states.get("failed", 0),
            needs_review=states.get("needs_review", 0),
            recorded_generation_cost_kopecks=int(customer_costs + example_costs),
            customer_generation_cost_kopecks=int(customer_costs),
            example_generation_cost_kopecks=int(example_costs),
            examples_without_reported_cost=s.scalar(
                select(func.count())
                .select_from(TemplateRun)
                .where(
                    TemplateRun.status.in_(
                        ("running", "succeeded", "failed", "needs_review", "submitting")
                    ),
                    TemplateRun.cost_kopecks == 0,
                    after(TemplateRun.created_at),
                )
            )
            or 0,
            order_videos_without_reported_cost=int(unreported),
        )

    def users(self, search: str, limit: int, offset: int) -> Page[UserRow]:
        order_counts = (
            select(Order.user_id, func.count().label("n"))
            .where(Order.paid_at.is_not(None))
            .group_by(Order.user_id)
            .subquery()
        )
        statement = select(User, func.coalesce(order_counts.c.n, 0)).outerjoin(
            order_counts, order_counts.c.user_id == User.id
        )
        if search:
            statement = statement.where(User.email.icontains(search, autoescape=True))
        total = self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = self.session.execute(
            statement.order_by(User.created_at.desc(), User.id.desc()).limit(limit).offset(offset)
        ).all()
        return Page(
            [
                UserRow(u.id, u.email, u.created_at, n, bool(u.free_access))
                for u, n in rows
            ],
            total,
            limit,
            offset,
        )

    def user_orders(self, user_id: uuid.UUID, limit: int, offset: int) -> Page[UserOrderRow]:
        statement = (
            select(Order, OrderVideo.status, OrderVideo.video_s3_key.is_not(None))
            .outerjoin(OrderVideo, OrderVideo.order_id == Order.id)
            .where(Order.user_id == user_id)
        )
        total = self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = self.session.execute(
            statement.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit).offset(offset)
        ).all()
        items = [
            UserOrderRow(
                o.id,
                o.created_at,
                o.product_title,
                o.amount_kopecks,
                o.status,
                generation,
                "photo" if is_photo(o.recipe_snapshot) else "video",
                generation == "succeeded" and bool(has_video),
            )
            for o, generation, has_video in rows
        ]
        return Page(items, total, limit, offset)

    def generations(self, search: str, status: str, limit: int, offset: int) -> Page[GenerationRow]:
        occurred = func.coalesce(OrderVideo.finished_at, OrderVideo.created_at)
        statement = (
            select(OrderVideo, Order, User.email)
            .join(Order, Order.id == OrderVideo.order_id)
            .outerjoin(User, User.id == Order.user_id)
        )
        if search:
            statement = statement.where(
                or_(
                    User.email.icontains(search, autoescape=True),
                    Order.product_title.icontains(search, autoescape=True),
                )
            )
        if status:
            statement = statement.where(OrderVideo.status == status)
        total = self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = self.session.execute(
            statement.order_by(occurred.desc(), OrderVideo.id.desc()).limit(limit).offset(offset)
        ).all()
        items = [
            GenerationRow(
                o.id,
                video.finished_at or video.created_at,
                email,
                o.product_title,
                o.amount_kopecks,
                "photo" if is_photo(o.recipe_snapshot) else "video",
                video.status,
                o.status,
                video.status == "succeeded" and video.video_s3_key is not None,
                o.source,
            )
            for video, o, email in rows
        ]
        return Page(items, total, limit, offset)

    def order_detail(self, order_id: uuid.UUID) -> GenerationDetail | None:
        row = self.session.execute(
            select(Order, OrderVideo, User.email, Product.fields)
            .outerjoin(OrderVideo, OrderVideo.order_id == Order.id)
            .outerjoin(User, User.id == Order.user_id)
            .outerjoin(Product, Product.id == Order.product_id)
            .where(Order.id == order_id)
        ).first()
        if row is None:
            return None
        order, video, email, fields = row
        return GenerationDetail(
            order.id,
            (video.finished_at or video.created_at) if video is not None else order.created_at,
            email,
            order.product_title,
            order.amount_kopecks,
            "photo" if is_photo(order.recipe_snapshot) else "video",
            video.status if video is not None else None,
            order.status,
            video is not None and video.status == "succeeded" and video.video_s3_key is not None,
            order.prompt,
            video.cost_kopecks if video is not None else None,
            video.error if video is not None else None,
            photo_labels(fields, self._live_photos(order)),
            order.source,
        )

    def _live_photos(self, order: Order) -> list[tuple[int, str]]:
        """Входные фото, файл которых ещё не стёрт. Пустой список — показывать нечего."""
        rows = self.session.execute(
            select(OrderPhoto.position, OrderPhoto.field_key, Photo.status)
            .join(Photo, Photo.id == OrderPhoto.photo_id)
            .where(OrderPhoto.order_id == order.id)
            .order_by(OrderPhoto.position)
        ).all()
        if rows:
            return [(int(pos), str(key)) for pos, key, status in rows if status != "purged"]
        if order.photo_id is None:
            return []
        status = self.session.scalar(select(Photo.status).where(Photo.id == order.photo_id))
        return [(0, "photo")] if status is not None and status != "purged" else []

    def product_checks(self, product_id: int) -> list[GenerationDetail]:
        """Админские проверки этого товара, новые сверху."""
        ids = self.session.scalars(
            select(Order.id)
            .where(Order.product_id == product_id, Order.source == "admin")
            .order_by(Order.created_at.desc(), Order.id.desc())
        ).all()
        items: list[GenerationDetail] = []
        for order_id in ids:
            detail = self.order_detail(order_id)
            if detail is not None:
                items.append(detail)
        return items

    def order_video_key(self, order_id: uuid.UUID) -> str | None:
        video = self.session.scalar(select(OrderVideo).where(OrderVideo.order_id == order_id))
        if video is None or not video.video_s3_key:
            return None
        return video.video_s3_key

    def order_photo_key(self, order_id: uuid.UUID, position: int) -> str | None:
        row = self.session.execute(
            select(Photo.s3_key, Photo.status)
            .join(OrderPhoto, OrderPhoto.photo_id == Photo.id)
            .where(OrderPhoto.order_id == order_id, OrderPhoto.position == position)
        ).first()
        if row is None and position == 0:
            bound = self.session.scalar(
                select(func.count()).select_from(OrderPhoto).where(OrderPhoto.order_id == order_id)
            )
            if not bound:
                row = self.session.execute(
                    select(Photo.s3_key, Photo.status)
                    .join(Order, Order.photo_id == Photo.id)
                    .where(Order.id == order_id)
                ).first()
        if row is None:
            return None
        key, status = row
        if status == "purged" or not key:
            return None
        return str(key)

    def _payment_statement(self) -> Select[Any]:
        statement = (
            select(
                PaymentAttempt,
                Order,
                User.email,
                Order.product_title,
                OrderVideo.status,
                NpdReceipt.receipt_status,
                NpdReceipt.email_status,
                NpdReceipt.receipt_url,
                Refund.status,
            )
            .join(Order, Order.id == PaymentAttempt.order_id)
            .outerjoin(User, User.id == Order.user_id)
            .outerjoin(OrderVideo, OrderVideo.order_id == Order.id)
            .outerjoin(NpdReceipt, NpdReceipt.payment_attempt_id == PaymentAttempt.id)
            .outerjoin(Refund, Refund.payment_attempt_id == PaymentAttempt.id)
        )
        return type_cast(Select[Any], statement)

    def payment(self, payment_id: uuid.UUID) -> PaymentRow | None:
        row = self.session.execute(
            self._payment_statement().where(PaymentAttempt.id == payment_id)
        ).first()
        return None if row is None else _payment_row(row)

    def payments(self, search: str, status: str, limit: int, offset: int) -> Page[PaymentRow]:
        statement = self._payment_statement()
        if search:
            statement = statement.where(
                or_(
                    User.email.icontains(search, autoescape=True),
                    cast(Order.id, String).icontains(search, autoescape=True),
                    PaymentAttempt.provider_payment_id.icontains(search, autoescape=True),
                )
            )
        if status:
            statement = statement.where(PaymentAttempt.status == status)
        total = self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = self.session.execute(
            statement.order_by(PaymentAttempt.created_at.desc(), PaymentAttempt.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return Page([_payment_row(row) for row in rows], total, limit, offset)


def _payment_row(row: Any) -> PaymentRow:
    p, o, email, title, gen, receipt_status, email_status, receipt_url, refund = row
    return PaymentRow(
        p.id,
        o.id,
        email,
        title,
        p.amount_kopecks,
        p.status,
        o.status,
        gen,
        p.provider_payment_id,
        receipt_status,
        email_status,
        receipt_url,
        p.created_at,
        refund,
    )
