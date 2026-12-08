"""Закрытые списки статусов. Их же видит клиент в OpenAPI как enum.

Значения — строки в БД. Новый статус добавляется здесь, затем в логике
и в сгенерированном клиенте фронта.
"""

from enum import StrEnum


# Жизненный цикл заказа.
class OrderStatus(StrEnum):
    awaiting_payment = "awaiting_payment"
    paid = "paid"
    generating = "generating"
    fulfilled = "fulfilled"
    failed = "failed"
    needs_review = "needs_review"
    refunding = "refunding"
    refunded = "refunded"
    canceled = "canceled"


# Попытка оплаты заказа (один платёж Robokassa).
class PaymentAttemptStatus(StrEnum):
    created = "created"
    pending = "pending"
    succeeded = "succeeded"
    canceled = "canceled"
    unknown = "unknown"
    needs_review = "needs_review"


# Фоновая задача генерации видео (заказ или песочница админки).
class GenerationStatus(StrEnum):
    queued = "queued"
    submitting = "submitting"
    submission_unknown = "submission_unknown"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    needs_review = "needs_review"


# Возврат денег (запись в нашей БД).
class RefundRecordStatus(StrEnum):
    requested = "requested"
    unknown = "unknown"
    pending = "pending"
    succeeded = "succeeded"
    canceled = "canceled"


# Состояние страницы получателя по секретной ссылке.
class ShareState(StrEnum):
    preparing = "preparing"
    ready = "ready"
    expired = "expired"
    unavailable = "unavailable"
