"""Ручная пауза разбора вместо суточного замка в Redis.

    python -m app.infrastructure.razbor.pause <order_id>            # поставить на паузу
    python -m app.infrastructure.razbor.pause <order_id> --resume   # вернуть в очередь

Разбор на паузе планировщик не отправляет и после падения не перезапускает: он берёт
только queued и running. Клиент видит «в очереди». Уже идущий процесс доработает сам.
При возврате счётчик запусков обнуляется: решение принял человек.
"""

from __future__ import annotations

import argparse
import uuid

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.domain.razbor.entities import PAUSED
from app.infrastructure.persistence.models import OrderReport


def pause(session: Session, order_id: uuid.UUID) -> bool:
    done = session.scalar(
        update(OrderReport)
        .where(OrderReport.order_id == order_id, OrderReport.status.in_(("queued", "running")))
        .values(status=PAUSED)
        .returning(OrderReport.id)
    )
    session.commit()
    return done is not None


def resume(session: Session, order_id: uuid.UUID) -> bool:
    done = session.scalar(
        update(OrderReport)
        .where(OrderReport.order_id == order_id, OrderReport.status == PAUSED)
        .values(status="queued", attempts=0)
        .returning(OrderReport.id)
    )
    session.commit()
    return done is not None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Пауза разбора")
    parser.add_argument("order_id", type=uuid.UUID)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)
    from app.infrastructure.persistence.session import get_sessionmaker

    with get_sessionmaker()() as session:
        ok = (resume if args.resume else pause)(session, args.order_id)
    action = "возвращён в очередь" if args.resume else "на паузе"
    print(f"разбор {args.order_id}: {action}" if ok else "отчёт не найден или статус не подходит")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
