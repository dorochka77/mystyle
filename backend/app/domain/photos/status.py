"""Статусы загруженного фото."""

CHECKED = "checked"
PROCESSING = "processing"
FAILED = "failed"
PURGED = "purged"
# Старые строки, уже нормализованные до очереди проверки.
UPLOADED = "uploaded"

# Не готово к показу и оформлению. Остальное (checked, uploaded и пустой статус
# у объектов вне сессии) считается готовым, если файл уже есть.
NOT_READY = frozenset({PROCESSING, FAILED, PURGED})


def is_ready(status: str | None) -> bool:
    return status not in NOT_READY
