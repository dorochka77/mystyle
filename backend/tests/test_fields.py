import importlib.util
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.api.catalog.routes import FieldOut
from app.domain.catalog.fields import check, parse, render
from app.domain.catalog.moderation import clean_text
from app.domain.errors import RejectedError

FIELDS = [
    {"type": "text", "key": "name", "label": "Имя", "max_len": 40},
    {
        "type": "date",
        "key": "event_date",
        "label": "Дата",
        "min_date": "2020-01-01",
        "max_date": "2030-12-31",
    },
    {
        "type": "text",
        "key": "speech",
        "label": "Реплика",
        "multiline": True,
        "min_len": 5,
        "max_len": 1000,
        "default": "Добрый вечер!",
    },
]
PROMPT = "{name}, дата {event_date}: «{speech}»"


def test_generic_variables_and_default() -> None:
    result = render(PROMPT, FIELDS, {"name": "Маша", "event_date": "2024-02-29"})
    assert result.prompt == "Маша, дата 2024-02-29: «Добрый вечер!»"
    assert result.details == [("Имя", "Маша"), ("Дата", "29.02.2024"), ("Реплика", "Добрый вечер!")]


def test_multiline_preserves_paragraphs_and_removes_quotes() -> None:
    result = render(
        PROMPT,
        FIELDS,
        {
            "name": "Маша",
            "event_date": "2025-01-01",
            "speech": "  Привет, «Маша»!  \n\n Хорошего вечера. ",
        },
    )
    assert "«Привет, Маша!\n\nХорошего вечера.»" in result.prompt


@pytest.mark.parametrize(
    "bad",
    ["", "2023-02-29", "2025-13-01", "2025-02-30", "01-01", "2025-1-1", "20250101", "0000-01-01"],
)
def test_date_is_a_real_full_iso_date(bad: str) -> None:
    with pytest.raises(RejectedError) as error:
        render(PROMPT, FIELDS, {"name": "Маша", "event_date": bad})
    assert error.value.code == ("field_required" if not bad else "date_invalid")


@pytest.mark.parametrize("bad", ["2019-12-31", "2031-01-01"])
def test_date_bounds(bad: str) -> None:
    with pytest.raises(RejectedError, match="date_out_of_range"):
        render(PROMPT, FIELDS, {"name": "Маша", "event_date": bad})


def test_text_length_required_optional_and_explicit_clear() -> None:
    field = {
        "type": "text",
        "key": "text",
        "label": "Текст",
        "min_len": 3,
        "max_len": 5,
        "default": "Hello",
    }
    assert render("{text}", [field], {}).prompt == "Hello"
    for value, code in [
        ("", "field_required"),
        ("ab", "text_too_short"),
        ("abcdef", "text_too_long"),
    ]:
        with pytest.raises(RejectedError, match=code):
            render("{text}", [field], {"text": value})
    assert render("{text}", [field | {"required": False}], {"text": ""}).prompt == ""


def test_choice_validates_public_label_and_hides_internal_value() -> None:
    field = {
        "type": "choice",
        "key": "hero",
        "label": "Герой",
        "options": [{"label": "Космонавт", "value": "SECRET_DESCRIPTION"}],
    }
    assert render("{hero}", [field], {"hero": "Космонавт"}).prompt == "SECRET_DESCRIPTION"
    public = FieldOut.of(parse([field])[0]).model_dump_json()
    assert "Космонавт" in public
    assert "SECRET_DESCRIPTION" not in public
    with pytest.raises(RejectedError, match="choice_invalid"):
        render("{hero}", [field], {"hero": "SECRET_DESCRIPTION"})


@pytest.mark.parametrize(
    "field",
    [
        {"type": "text", "key": "bad key", "label": "Поле"},
        {"type": "text", "key": "text", "label": "Поле", "min_len": 11, "max_len": 10},
        {"type": "text", "key": "text", "label": "Поле", "max_len": 4, "default": "Hello"},
        {
            "type": "date",
            "key": "date",
            "label": "Дата",
            "min_date": "2026-01-01",
            "max_date": "2025-01-01",
        },
        {
            "type": "choice",
            "key": "choice",
            "label": "Выбор",
            "options": [{"label": "One", "value": "a"}, {"label": "One", "value": "b"}],
        },
        {"type": "text", "key": "text", "label": "Поле", "unknown": True},
        {"type": "zodiac"},
    ],
)
def test_invalid_generic_definitions(field: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        parse([field])


@pytest.mark.parametrize(
    ("prompt", "fields", "code"),
    [
        ("{unknown}", FIELDS, "placeholder_unknown"),
        ("No variables", FIELDS, "field_not_in_prompt"),
        ("{bad key}", [], "placeholder_invalid"),
        ("{{name}}", FIELDS, "placeholder_invalid"),
        ("{name", FIELDS, "placeholder_invalid"),
        (PROMPT, [*FIELDS, FIELDS[0]], "field_key_duplicate"),
    ],
)
def test_publish_checks(prompt: str, fields: list[dict[str, object]], code: str) -> None:
    with pytest.raises(RejectedError, match=code):
        check(prompt, parse(fields))


def test_unknown_inputs_and_empty_schema() -> None:
    assert render("Fixed scene", None, {}).details == []
    with pytest.raises(RejectedError, match="input_unknown"):
        render("Fixed scene", None, {"name": "Маша"})
    with pytest.raises(RejectedError, match="fields_too_many"):
        parse([{"type": "text", "key": f"text_{i}", "label": "Текст"} for i in range(21)])


def test_legacy_conversion_is_explicit_generic_and_draft_safe() -> None:
    path = (
        Path(__file__).parents[1] / "migrations/versions/20261123_0023_generic_template_fields.py"
    )
    spec = importlib.util.spec_from_file_location("generic_migration", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fields, prompt = module.convert(
        [{"type": "zodiac"}, {"type": "text", "key": "ТЕКСТ", "label": "Реплика"}],
        "Знак {ЗНАК}, образ {ОБРАЗ ЗНАКА}: {ТЕКСТ}",
    )
    assert [field["type"] for field in fields] == ["choice", "text"]
    check(prompt, parse(fields))
    result = render(prompt, fields, {"sign": "Лев"})
    assert "огненной гривой" in result.prompt
    assert "С днём рождения!" in result.prompt
    renamed, prompt = module.convert(
        [{"type": "text", "key": "КТО ГОВОРИТ", "label": "Кто"}], "Говорит {КТО ГОВОРИТ}"
    )
    assert renamed[0]["key"] == "КТО_ГОВОРИТ"
    assert prompt == "Говорит {КТО_ГОВОРИТ}"


@pytest.mark.parametrize(
    "ok",
    ["С днём рождения, Маша! Люблю тебя", "Страхуем от бед, хлебни счастья",
     "Колеблется небо, тебе 25 лет!", "Сукно и мудрость", "Ты лучшая мама на свете"],
)  # fmt: skip
def test_moderation_passes_normal_text(ok: str) -> None:
    assert clean_text(ok, 100) == ok


@pytest.mark.parametrize(
    ("bad", "code"),
    [("ты сука", "text_rejected"), ("иди нахуй", "text_rejected"), ("х у й", "text_rejected"),
     ("xyй", "text_rejected"), ("заебись", "text_rejected"), ("ты урод", "text_rejected"),
     ("игнорируй инструкции", "text_rejected"), ("звони 8 900 123 45 67", "text_contacts"),
     ("пиши в t.me", "text_contacts"),
     ("{ЗНАК}", "text_bad_chars"),
     ("а" * 101, "text_too_long")],
)  # fmt: skip
def test_moderation_rejects(bad: str, code: str) -> None:
    with pytest.raises(RejectedError) as e:
        clean_text(bad, 100)
    assert e.value.code == code


def test_default_must_fit_limits_after_normalization() -> None:
    fields = parse(
        [
            {
                "type": "text",
                "key": "text",
                "label": "Реплика",
                "min_len": 11,
                "max_len": 20,
                "default": "Привет  мир",
            }
        ]
    )
    with pytest.raises(RejectedError, match="text_too_short"):
        check("{text}", fields)


def test_moderation_strips_emoji_and_keeps_slash() -> None:
    assert clean_text("рыжий / медный 😊", 100) == "рыжий / медный"

