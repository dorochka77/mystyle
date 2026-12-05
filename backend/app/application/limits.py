"""Request-counter port; Redis failures never leak to HTTP code."""

from typing import Protocol


class LimitUnavailableError(Exception):
    pass


class Limiter(Protocol):
    def count(self, key: str, window_s: int) -> int:
        """Сколько запросов уже в текущем окне, без увеличения счётчика."""
        ...

    def hit(self, key: str, window_s: int) -> int:
        """Засчитать запрос и вернуть, сколько их было в текущем окне."""
        ...
