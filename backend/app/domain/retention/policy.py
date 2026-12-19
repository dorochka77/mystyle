"""Единый срок доступности готового файла, независимо от задержки уборки S3."""

from datetime import UTC, datetime, timedelta

VIDEO_KEEP = timedelta(days=30)


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def video_deadline(
    finished_at: datetime | None, paid_at: datetime | None, created_at: datetime
) -> datetime:
    return aware(finished_at or paid_at or created_at) + VIDEO_KEEP


UNPAID_KEEP = timedelta(days=3)
# Готовый разбор (картинки, копия лица, PDF) доступен 30 дней с момента готовности.
RAZBOR_KEEP = timedelta(days=30)
# Бесплатный мини-разбор (текст и 1 образ с водяным знаком) хранится 7 дней.
FREE_PREVIEW_KEEP = timedelta(days=7)


def razbor_deadline(finished_at: datetime | None, created_at: datetime) -> datetime:
    return aware(finished_at or created_at) + RAZBOR_KEEP


DONE = ("fulfilled", "failed", "refunded")
PURGED = "purged"

CHALLENGE_KEEP = timedelta(days=1)
EXTERNAL_ACTIVE = ("running", "submitting", "submission_unknown")
