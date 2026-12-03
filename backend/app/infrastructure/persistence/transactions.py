"""SQLAlchemy transaction adapter; no use-case or query DSL hidden here."""

from typing import TypeVar

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.entities import Entity
from app.domain.errors import PersistenceConflict

Record = TypeVar("Record", bound=Entity)


class SqlTransaction:
    def __init__(self, session: Session) -> None:
        self.session = session

    def commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as error:
            raise PersistenceConflict() from error

    def rollback(self) -> None:
        self.session.rollback()

    def flush(self) -> None:
        self.session.flush()

    def refresh(self, entity: Entity, *, with_for_update: bool = False) -> None:
        self.session.refresh(entity, with_for_update=with_for_update)

    def _persist(self, record: Record, mapped: type[Record]) -> Record:
        # Loaded mapped records already implement the domain interface. New domain records
        # are mapped once, before the application keeps using the returned tracked record.
        row = record if isinstance(record, mapped) else mapped(**vars(record))
        self.session.add(row)
        return row
