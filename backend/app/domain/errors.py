"""Ошибки бизнес-логики. Слой API превращает их в HTTP-ответ `{"detail": code}`.

Сервисы не знают про HTTP: они бросают ошибку нужного вида с кодом, а статус выбирает
обработчик в `api/errors.py`.
"""


class AppError(Exception):
    """Базовая ошибка: `code` уходит клиенту как есть, по нему фронт показывает текст."""

    status = 400

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class NotFoundError(AppError):
    status = 404


class RejectedError(AppError):
    """Запрос понятен, но данные не подходят (фото без лица, некорректные поля шаблона)."""

    status = 422


class TooLargeError(AppError):
    status = 413


class LoginRequiredError(AppError):
    status = 401


class UnavailableError(AppError):
    """Внешний сервис не ответил; повтор безопасен."""

    status = 503


class ConflictError(AppError):
    """Такое уже есть (занятый slug)."""

    status = 409


class LimitError(AppError):
    """Исчерпан лимит (суточный бюджет песочницы)."""

    status = 429


class PersistenceConflict(Exception):
    """A uniqueness/integrity conflict, independent of the persistence driver."""
