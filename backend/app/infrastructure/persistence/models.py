"""Базовые таблицы каркаса."""

import secrets
import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.auth import entities as entities_auth
from app.domain.catalog import entities as entities_catalog
from app.domain.funnel import entities as entities_funnel
from app.domain.generation import entities as entities_generation
from app.domain.orders import entities as entities_orders
from app.domain.partners import entities as entities_partners
from app.domain.payments import entities as entities_payments
from app.domain.photos import entities as entities_photos
from app.domain.promo import entities as entities_promo
from app.domain.razbor import entities as entities_razbor
from app.domain.receipts import entities as entities_receipts
from app.infrastructure.persistence.session import Base


class SystemFlag(Base, entities_generation.SystemFlag):
    """Системные флаги, например аварийная остановка новых генераций."""

    __tablename__ = "system_flags"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ProviderGate(Base, entities_generation.ProviderGate):
    """Строка для короткой транзакционной блокировки общего лимита провайдера."""

    __tablename__ = "provider_gates"

    provider: Mapped[str] = mapped_column(String(32), primary_key=True)


class Template(Base, entities_catalog.Template):
    """Черновик Студии: редактируется, на витрину не попадает."""

    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    description: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration_s: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    price_kopecks: Mapped[int | None] = mapped_column(Integer)
    generation_config: Mapped[dict[str, object] | None] = mapped_column(JSON)
    fields: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    sample_inputs: Mapped[dict[str, str] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Category(Base, entities_catalog.Category):
    """Категория витрины: лента на главной, не часть рецепта товара."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Product(Base, entities_catalog.Product):
    """Готовый шаблон: из загруженного примера или успешной генерации, рецепт дальше не меняется.

    Промпт внутренний и наружу не отдаётся.
    """

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generation_config: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    duration_s: Mapped[int] = mapped_column(Integer, nullable=False)
    price_kopecks: Mapped[int] = mapped_column(Integer, nullable=False)
    example_video_s3_key: Mapped[str] = mapped_column(String(200), nullable=False)
    poster_s3_key: Mapped[str] = mapped_column(String(200), nullable=False)
    example_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    # Универсальная схема полей покупателя; см. catalog/fields.py.
    fields: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    category_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )
    category: Mapped[Category | None] = relationship()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class User(Base, entities_auth.User):
    """Покупатель. Email хранится нормализованным (нижний регистр, без пробелов)."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Бесплатный доступ, выданный в админке: разбор и доплата «Образ в других цветах» за 0 ₽.
    free_access: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class Consent(Base, entities_auth.Consent):
    """Согласие с документом: какая версия и когда принята. Нужно как доказательство."""

    __tablename__ = "consents"
    __table_args__ = (UniqueConstraint("user_id", "document", "version"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LoginChallenge(Base, entities_auth.LoginChallenge):
    """Код входа. Ни email, ни код открытым текстом не храним: только HMAC."""

    __tablename__ = "login_challenges"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resend_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Photo(Base, entities_photos.Photo):
    """Загруженное фото. Пока заказ не оформлен, принадлежит черновику (хэш cookie)."""

    __tablename__ = "photos"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    draft_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    visitor_hash: Mapped[str | None] = mapped_column(String(64))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    s3_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded")
    reject_code: Mapped[str | None] = mapped_column(String(64))
    # Рамка главного лица в пикселях нормализованного фото: нужна для кадрирования.
    face_x: Mapped[int | None] = mapped_column(Integer)
    face_y: Mapped[int | None] = mapped_column(Integer)
    face_w: Mapped[int | None] = mapped_column(Integer)
    face_h: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class Order(Base, entities_orders.Order):
    """Заказ ролика. Цена и длительность фиксируются в момент создания."""

    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    draft_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    photo_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("photos.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    media_fingerprint: Mapped[str | None] = mapped_column(String(64), index=True)
    # Удаление шаблона не трогает заказ: ссылка обнуляется, название и адрес остаются.
    product_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="SET NULL"), index=True
    )
    product_title: Mapped[str] = mapped_column(String(120), nullable=False)
    product_slug: Mapped[str] = mapped_column(String(64), nullable=False)
    duration_s: Mapped[int] = mapped_column(Integer, nullable=False)
    recipe_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSON)
    # Снимок промпта на момент заказа: правка сценария не меняет оплаченные ролики.
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    # Что покупатель ввёл в полях сценария: [[подпись, значение], ...].
    inputs: Mapped[list[list[str]] | None] = mapped_column(JSON)
    amount_kopecks: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    # awaiting_payment → paid
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="awaiting_payment")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Каждый готовый ролик можно передать по непредсказуемой ссылке без входа.
    share_token: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, default=lambda: secrets.token_urlsafe(24)
    )
    gift_from: Mapped[str | None] = mapped_column(String(60))
    gift_message: Mapped[str | None] = mapped_column(String(200))
    # customer — покупка через Robokassa; admin — проверка из админки, без платежа.
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="customer", server_default="customer"
    )
    # Промокод, по которому посчитана сумма разбора. Пусто, если платили без промокода.
    promo_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)


class PaymentAttempt(Base, entities_payments.PaymentAttempt):
    """Попытка оплаты. Ключ идемпотентности сохраняется до запроса к платёжке."""

    __tablename__ = "payment_attempts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    __table_args__ = (UniqueConstraint("order_id", "sequence", name="uq_payment_attempt_sequence"),)

    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    idempotence_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    amount_kopecks: Mapped[int] = mapped_column(Integer, nullable=False)
    # created → pending → succeeded | canceled; unknown — сеть оборвалась, нужна сверка
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="created")
    confirmation_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OrderVideo(Base, entities_generation.OrderVideo):
    """Одна генерация на заказ. Платный запуск автоматически не повторяется."""

    __tablename__ = "order_videos"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    resolution: Mapped[str] = mapped_column(String(8), nullable=False)
    # queued → submitting → running → succeeded | failed; submission_unknown → ручная сверка
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    provider_job_id: Mapped[str | None] = mapped_column(String(255))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Фактическая стоимость у провайдера по всем попыткам, в копейках.
    cost_kopecks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Стоимость прошлых, уже завершённых попыток: к ней прибавляется цена текущей задачи.
    settled_cost_kopecks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(String(300))
    video_s3_key: Mapped[str | None] = mapped_column(String(200))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Письмо «ролик готов» отправляется после фиксации результата и повторяется при сбое.
    ready_mail_status: Mapped[str | None] = mapped_column(String(16), index=True)
    ready_mail_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OrderReport(Base, entities_razbor.OrderReport):
    """Одна запись разбора на заказ: шаг для экрана ожидания, готовый текст и ключи картинок."""

    __tablename__ = "order_reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # queued → running → succeeded | failed
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", index=True)
    step: Mapped[str] = mapped_column(String(16), nullable=False, default="check")
    images_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    images_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    report: Mapped[dict[str, object] | None] = mapped_column(JSON)
    image_keys: Mapped[dict[str, str] | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(String(300))
    cost_kopecks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Срок хранения вышел: файлы и текст удалены.
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    regenerations_used: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Сколько раз разбор запускался. После падения воркера повтор ограничен.
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    regen_queue: Mapped[list[str] | None] = mapped_column(JSON)
    color_sets: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Refund(Base, entities_payments.Refund):
    """Возврат денег за заказ. Ключ идемпотентности сохраняется до запроса к платёжке."""

    __tablename__ = "refunds"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    payment_attempt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("payment_attempts.id", ondelete="CASCADE"), nullable=False
    )
    idempotence_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    amount_kopecks: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    # requested → succeeded | failed; unknown — сеть оборвалась, повторим тем же ключом
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="requested")
    provider_refund_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TemplateRun(Base, entities_generation.TemplateRun):
    """Административный пример из неизменяемого рецепта шаблона."""

    __tablename__ = "template_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    template_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("templates.id", ondelete="SET NULL"), index=True
    )
    product_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="SET NULL"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    duration_s: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    resolution: Mapped[str] = mapped_column(String(8), nullable=False)
    recipe_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSON)
    # queued → running → succeeded | failed
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", index=True)
    provider_job_id: Mapped[str | None] = mapped_column(String(255))
    cost_kopecks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(String(300))
    source_purged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    frame_s3_key: Mapped[str | None] = mapped_column(String(200))
    video_s3_key: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrderPhoto(Base, entities_orders.OrderPhoto):
    """Immutable ordered source bindings. photo_id on Order is a legacy projection only."""

    __tablename__ = "order_photos"
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_key: Mapped[str] = mapped_column(String(50), nullable=False)
    photo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("photos.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    __table_args__ = (UniqueConstraint("order_id", "photo_id"),)


class TemplateRunPhoto(Base, entities_generation.TemplateRunPhoto):
    __tablename__ = "template_run_photos"
    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("template_runs.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_key: Mapped[str] = mapped_column(String(50), nullable=False)
    photo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("photos.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    __table_args__ = (UniqueConstraint("run_id", "photo_id"),)


class NpdReceipt(Base, entities_receipts.NpdReceipt):
    """One NPD receipt and email-delivery job per confirmed payment."""

    __tablename__ = "npd_receipts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    payment_attempt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("payment_attempts.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount_kopecks: Mapped[int] = mapped_column(Integer, nullable=False)
    service_name: Mapped[str] = mapped_column(String(200), nullable=False)
    operation_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    customer_email: Mapped[str | None] = mapped_column(String(254))
    receipt_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", index=True
    )
    email_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    receipt_uuid: Mapped[str | None] = mapped_column(String(64), unique=True)
    receipt_url: Mapped[str | None] = mapped_column(String(500))
    inn: Mapped[str | None] = mapped_column(String(12))
    cancel_status: Mapped[str | None] = mapped_column(String(24))
    last_error: Mapped[str | None] = mapped_column(String(64))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class NalogSession(Base, entities_receipts.NalogSession):
    """Encrypted Moy Nalog access/refresh tokens and device id."""

    __tablename__ = "nalog_sessions"

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    inn: Mapped[str | None] = mapped_column(String(12))
    token_expire_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="disconnected")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FunnelEvent(Base, entities_funnel.FunnelEvent):
    """Один шаг воронки на посетителя за московские сутки. Без фото и без почты."""

    __tablename__ = "funnel_events"
    __table_args__ = (
        UniqueConstraint("visitor_hash", "step", "day", name="uq_funnel_visitor_step_day"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    visitor_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # site — открыл сайт; upload_page — открыл загрузку фото; photo_uploaded — фото принято.
    step: Mapped[str] = mapped_column(String(32), nullable=False)
    day: Mapped[str] = mapped_column(String(10), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )


class Partner(Base, entities_partners.Partner):
    """Блогер с личной ссылкой `?ref=slug`. Не удаляется: от него зависят начисления и выплаты."""

    __tablename__ = "partners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Доля блогера в процентах от оплаченного разбора; фиксируется на заказе при привязке.
    percent: Mapped[int] = mapped_column(Integer, nullable=False, default=50, server_default="50")
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="", server_default="")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PartnerClick(Base, entities_partners.PartnerClick):
    """Один переход по ссылке блогера на посетителя за московские сутки."""

    __tablename__ = "partner_clicks"
    __table_args__ = (
        UniqueConstraint("partner_id", "visitor_hash", "day", name="uq_partner_click_day"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    partner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("partners.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    visitor_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    day: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )


class PartnerOrder(Base, entities_partners.PartnerOrder):
    """Заказ, привязанный к блогеру. Процент фиксируется в момент привязки."""

    __tablename__ = "partner_orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    partner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("partners.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    percent: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PartnerPayout(Base, entities_partners.PartnerPayout):
    """Выплата блогеру: деньги владелец переводит сам, здесь только запись."""

    __tablename__ = "partner_payouts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    partner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("partners.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount_kopecks: Mapped[int] = mapped_column(Integer, nullable=False)
    paid_on: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PromoCode(Base, entities_promo.PromoCode):
    """Промокод на разбор: цена после скидки, обычно 100 ₽ при цене 200 ₽."""

    __tablename__ = "promo_codes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    price_kopecks: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10000, server_default="10000"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FreePreview(Base, entities_razbor.FreePreview):
    """Бесплатный мини-разбор до оплаты: текст, палитра и 1 образ с водяным знаком."""

    __tablename__ = "free_previews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    photo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("photos.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    draft_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    visitor_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    device_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    day: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    limit_reason: Mapped[str | None] = mapped_column(String(64))
    error_code: Mapped[str | None] = mapped_column(String(64))
    report: Mapped[dict[str, object] | None] = mapped_column(JSON)
    image_key: Mapped[str | None] = mapped_column(String(255))
    face_embedding: Mapped[list[float] | None] = mapped_column(JSON)
    cost_kopecks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
