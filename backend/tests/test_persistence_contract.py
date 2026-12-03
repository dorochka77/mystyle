"""Каждая ORM-модель реализует чистую запись из domain без ORM внутри domain."""

import importlib

from app.domain.entities import Entity
from app.infrastructure.persistence.models import Base


def test_domain_records_match_database_metadata() -> None:
    for mapper in Base.registry.mappers:
        mapped = mapper.class_
        record = next(base for base in mapped.__bases__ if issubclass(base, Entity))
        assert record.__module__.split(".")[:2] == ["app", "domain"]
        assert set(record.__annotations__) == {column.key for column in mapper.columns}
        module = importlib.import_module(record.__module__)
        assert not any(name in vars(module) for name in ("Mapped", "Session", "select", "Base"))
