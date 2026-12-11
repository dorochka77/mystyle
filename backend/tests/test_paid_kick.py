"""Сразу после оплаты разбор ставится в очередь, не дожидаясь планировщика."""

from collections.abc import Callable

from app.api.payments.routes import _kick


def test_kick_calls_dispatch() -> None:
    calls: list[int] = []
    _kick(lambda: calls.append(1))
    assert calls == [1]


def test_kick_failure_is_swallowed() -> None:
    def boom() -> None:
        raise ConnectionError("redis down")

    kick: Callable[[], None] = boom
    _kick(kick)
