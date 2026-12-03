"""Typed photo inputs: schema order, exact cardinality and resource limits."""

import hashlib
import json
import uuid
from typing import Annotated

from pydantic import Field

from app.domain.catalog.fields import MAX_FIELDS, MAX_PHOTOS, PhotoField, parse
from app.domain.errors import RejectedError

PhotoInputs = dict[
    Annotated[str, Field(max_length=50)], Annotated[list[uuid.UUID], Field(max_length=MAX_PHOTOS)]
]


def ordered_photos(
    raw_fields: object, values: dict[str, list[uuid.UUID]]
) -> list[tuple[str, uuid.UUID]]:
    definitions = [f for f in parse(raw_fields) if isinstance(f, PhotoField)]
    if len(values) > MAX_FIELDS or set(values) - {f.key for f in definitions}:
        raise RejectedError("photo_input_unknown")
    result: list[tuple[str, uuid.UUID]] = []
    for field in definitions:
        ids = values.get(field.key, [])
        if len(ids) != field.count and not (not field.required and not ids):
            raise RejectedError("photo_count_invalid")
        result.extend((field.key, identifier) for identifier in ids)
    if len(result) > MAX_PHOTOS:
        raise RejectedError("photos_too_many")
    if len({identifier for _, identifier in result}) != len(result):
        raise RejectedError("photo_duplicate")
    return result


def fingerprint(bindings: list[tuple[str, uuid.UUID]]) -> str:
    return hashlib.sha256(
        json.dumps([(k, str(v)) for k, v in bindings], separators=(",", ":")).encode()
    ).hexdigest()


def maximum_photos(raw_fields: object) -> int:
    return sum(f.count for f in parse(raw_fields) if isinstance(f, PhotoField))


def minimum_photos(raw_fields: object) -> int:
    return sum(f.count for f in parse(raw_fields) if isinstance(f, PhotoField) and f.required)
