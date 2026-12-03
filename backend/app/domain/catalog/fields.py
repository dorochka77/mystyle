"""Универсальные переменные шаблона. Чистые правила без ORM и HTTP."""

import re
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

from app.domain.catalog.moderation import clean_text
from app.domain.errors import RejectedError

KEY = r"^[A-Za-zА-Яа-яЁё_][A-Za-zА-Яа-яЁё0-9_]{0,49}$"
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
MAX_FIELDS = 20
MAX_TEXT_LENGTH = 4000
InputValues = dict[
    Annotated[str, Field(max_length=50)], Annotated[str, Field(max_length=MAX_TEXT_LENGTH)]
]


class FieldBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    key: str = Field(pattern=KEY)
    label: str = Field(min_length=1, max_length=80)
    required: bool = True
    help_text: str = Field(default="", max_length=240)


class ChoiceOption(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=80)
    # Только для сборки промпта; в публичном API значения нет.
    value: str = Field(min_length=1, max_length=1000)


class ChoiceField(FieldBase):
    type: Literal["choice"]
    options: list[ChoiceOption] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def unique_options(self) -> "ChoiceField":
        labels = [option.label for option in self.options]
        if len(labels) != len(set(labels)):
            raise ValueError("choice labels must be unique")
        return self


class TextField(FieldBase):
    type: Literal["text"]
    multiline: bool = False
    min_len: int = Field(default=0, ge=0, le=MAX_TEXT_LENGTH)
    max_len: int = Field(default=100, ge=1, le=MAX_TEXT_LENGTH)
    default: str = Field(default="", max_length=MAX_TEXT_LENGTH)
    placeholder: str = Field(default="", max_length=160)

    @model_validator(mode="after")
    def valid_limits(self) -> "TextField":
        if self.min_len > self.max_len:
            raise ValueError("minimum length exceeds maximum")
        if len(self.default) > self.max_len:
            raise ValueError("default exceeds maximum length")
        if self.default and len(self.default) < self.min_len:
            raise ValueError("default is shorter than minimum length")
        return self


class DateField(FieldBase):
    type: Literal["date"]
    min_date: date | None = None
    max_date: date | None = None

    @model_validator(mode="after")
    def valid_range(self) -> "DateField":
        if self.min_date and self.max_date and self.min_date > self.max_date:
            raise ValueError("minimum date exceeds maximum")
        return self


MAX_PHOTOS = 30  # Resource bound, not a claim about any provider model.
MAX_PHOTO_BYTES = 30 * 1024 * 1024  # normalized bytes, before base64 expansion


class PhotoField(FieldBase):
    type: Literal["photo"]
    count: int = Field(default=1, ge=1, le=MAX_PHOTOS, strict=True)
    # На фото можно несколько людей (семья, пара): без проверки «одно лицо».
    group: bool = False


FieldDef = Annotated[ChoiceField | TextField | DateField | PhotoField, Field(discriminator="type")]
_fields = TypeAdapter(list[FieldDef])


def parse(raw: object) -> list[ChoiceField | TextField | DateField | PhotoField]:
    if raw is None:
        return []
    result = list(_fields.validate_python(raw))
    if sum(f.count for f in result if isinstance(f, PhotoField)) > MAX_PHOTOS:
        raise RejectedError("photos_too_many")
    if len(result) > MAX_FIELDS:
        raise RejectedError("fields_too_many")
    return result


def keys_of(fields: list[ChoiceField | TextField | DateField | PhotoField]) -> list[str]:
    return [field.key for field in fields]


def check(prompt: str, fields: list[ChoiceField | TextField | DateField | PhotoField]) -> None:
    keys = keys_of(fields)
    if len(keys) != len(set(keys)):
        raise RejectedError("field_key_duplicate")
    scalar_keys = {f.key for f in fields if not isinstance(f, PhotoField)}
    placeholders = PLACEHOLDER.findall(prompt)
    if any(not re.fullmatch(KEY, key) for key in placeholders):
        raise RejectedError("placeholder_invalid")
    if prompt.count("{") != len(placeholders) or prompt.count("}") != len(placeholders):
        raise RejectedError("placeholder_invalid")
    used = set(placeholders)
    if used - scalar_keys:
        raise RejectedError("placeholder_unknown")
    if scalar_keys - used:
        raise RejectedError("field_not_in_prompt")
    for field in fields:
        if isinstance(field, TextField) and field.default:
            text = clean_text(field.default, field.max_len, multiline=field.multiline)
            if len(text) < field.min_len or (field.required and not text):
                raise RejectedError("text_too_short")


@dataclass(frozen=True)
class Rendered:
    prompt: str
    details: list[tuple[str, str]]


def render(prompt: str, raw_fields: object, inputs: dict[str, str]) -> Rendered:
    fields = parse(raw_fields)
    check(prompt, fields)
    if set(inputs) - {f.key for f in fields if not isinstance(f, PhotoField)}:
        raise RejectedError("input_unknown")
    values: dict[str, str] = {}
    details: list[tuple[str, str]] = []
    for field in fields:
        if isinstance(field, PhotoField):
            continue
        raw = inputs.get(field.key, field.default if isinstance(field, TextField) else "").strip()
        if not raw:
            if field.required:
                raise RejectedError("field_required")
            values[field.key] = ""
            continue
        if isinstance(field, ChoiceField):
            selected = next((option for option in field.options if option.label == raw), None)
            if selected is None:
                raise RejectedError("choice_invalid")
            values[field.key] = selected.value
            details.append((field.label, selected.label))
        elif isinstance(field, DateField):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
                raise RejectedError("date_invalid")
            try:
                selected_date = date.fromisoformat(raw)
            except ValueError:
                raise RejectedError("date_invalid") from None
            if (field.min_date and selected_date < field.min_date) or (
                field.max_date and selected_date > field.max_date
            ):
                raise RejectedError("date_out_of_range")
            values[field.key] = selected_date.isoformat()
            details.append((field.label, selected_date.strftime("%d.%m.%Y")))
        else:
            text = clean_text(raw, field.max_len, multiline=field.multiline)
            if len(text) < field.min_len:
                raise RejectedError("text_too_short")
            values[field.key] = text
            details.append((field.label, text))
    # Один проход: введённый текст не становится новым шаблоном и не интерполируется повторно.
    return Rendered(PLACEHOLDER.sub(lambda match: values[match[1]], prompt), details)


def validate_admin(raw: object) -> list[dict[str, object]]:
    try:
        return [field.model_dump(mode="json") for field in parse(raw)]
    except ValidationError as error:
        raise RejectedError("fields_invalid") from error
