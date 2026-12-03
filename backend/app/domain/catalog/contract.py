"""Контракт переменных промта. Шаблон — это только промт: поля клиента и длительность
берутся из переменных в двойных фигурных скобках. Чистые правила, без ORM и HTTP.

Переменные (имена строго фиксированы):
- ``{{photo1}}``, ``{{photo2}}`` … — фото клиента, номера подряд с 1. Сколько фото можно и
  как они уходят в модель, зависит от модели шаблона:
  референсами (до 9–10 фото) — в промте подставляется «image 1», «image 2»…;
  кадрами — photo1 первый кадр ролика, photo2 последний (если модель умеет), в промте
  «the opening frame» / «the closing frame». Подпись поля: ``{{photo1:Ваше фото}}``.
  Флаги после номера: ``?`` — фото необязательное (в промт ничего не подставляется,
  модель получает только загруженные фото), ``+`` — на фото можно несколько людей
  (семья, пара), без проверки «одно лицо». Пример: ``{{photo2?+:Второй человек}}``.
- ``{{text}}``, ``{{text2}}`` … ``{{text5}}`` — текст клиента, вставляется в промт как есть.
  Подпись поля: ``{{text:Имя на открытке}}``. Свой лимит символов (до 60) — числом
  в конце: ``{{text:Имя:20}}``. Одна переменная может стоять в промте несколько раз —
  значение одно.
- ``{{choice:Лес|Море}}``, ``{{choice2:…}}`` … ``{{choice5:…}}`` — выбор из вариантов.
  Вариант ``Лес=in a snowy forest``: клиент видит «Лес», в промт уходит текст после «=».
  Подпись поля: ``{{choice:Где снимаем?:Лес|Море}}``. Варианты задаются один раз,
  дальше можно ставить просто ``{{choice}}``.
- ``{{duration:12}}`` — длительность ролика в секундах, ровно одна, из тех, что делает
  выбранная модель (общих рамок у продукта нет). В промт не попадает, уходит параметром API.

Внутри шаблон хранится в старом формате (подстановки ``{key}`` + список полей), поэтому
заказ и генерация собирают промт тем же кодом, что и раньше.
"""

import re
from dataclasses import dataclass, field

from app.domain.catalog import fields as catalog_fields
from app.domain.errors import RejectedError
from app.domain.generation.models import ImageMode

TOKEN = re.compile(r"\{\{([^{}]*)\}\}")
NAME = re.compile(r"^(photo|text|choice|duration)([1-9][0-9]?)?([?+]*)$")
MAX_TEXTS = MAX_CHOICES = 5
TEXT_MAX_LENGTH = 60
PHOTO_TEXT = {1: "the opening frame", 2: "the closing frame"}


class ContractError(RejectedError):
    """Промт не по контракту; `details` — понятное объяснение для админки."""

    def __init__(self, details: str) -> None:
        super().__init__("prompt_contract_invalid")
        self.details = details


@dataclass
class Compiled:
    prompt: str  # промт с подстановками {key} для fields.render
    fields: list[dict[str, object]]
    duration_s: int
    photos: int
    notes: list[str] = field(default_factory=list)


def _label(raw: str, default: str) -> str:
    text = raw.strip()
    if len(text) > 80:
        raise ContractError(f"подпись «{text[:20]}…» длиннее 80 символов")
    return text or default


def _options(key: str, raw: str) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for part in raw.split("|"):
        label, _, value = part.partition("=")
        label, value = label.strip(), value.strip() or label.strip()
        if not label:
            raise ContractError(f"{{{{{key}}}}}: пустой вариант")
        if len(label) > 80 or len(value) > 1000:
            raise ContractError(f"{{{{{key}}}}}: вариант «{label[:20]}» слишком длинный")
        result.append({"label": label, "value": value})
    if len(result) < 2:
        raise ContractError(f"{{{{{key}}}}}: нужно минимум два варианта через «|»")
    if len({o["label"] for o in result}) != len(result):
        raise ContractError(f"{{{{{key}}}}}: варианты повторяются")
    return result


def compile_prompt(
    source: str,
    *,
    max_photos: int = 2,
    image_mode: ImageMode = "first_frame",
    photo: bool = False,
) -> Compiled:
    """Разбирает промт по контракту для модели, которая принимает `max_photos` фото
    в режиме `image_mode`. Любое расхождение — ContractError с объяснением."""
    if not source.strip():
        raise ContractError("промт пустой")
    rest = TOKEN.sub("", source)
    if "{" in rest or "}" in rest:
        raise ContractError("одиночная фигурная скобка: переменные пишутся как {{text}}")

    photos: dict[int, str] = {}
    photo_flags: dict[int, str] = {}
    text_max: dict[str, int] = {}
    texts: dict[str, str | None] = {}
    choices: dict[str, tuple[str, list[dict[str, str]]] | None] = {}
    order: list[str] = []
    durations: list[int] = []

    for match in TOKEN.finditer(source):
        name, sep, arg = match[1].strip().partition(":")
        name = name.strip()
        found = NAME.match(name)
        if not found:
            raise ContractError(
                f"неизвестная переменная {{{{{name}}}}}: можно photo1, photo2, text, text2…"
                " choice, choice2… и duration"
            )
        kind, number, flags = found[1], found[2] or "", found[3]
        if flags and kind != "photo":
            raise ContractError(f"флаги «?» и «+» бывают только у фото: {{{{{name}}}}}")
        if kind == "duration":
            if number or not sep:
                raise ContractError("длительность пишется как {{duration:12}}")
            if not arg.strip().isdigit():
                raise ContractError("длительность — целое число секунд, например {{duration:12}}")
            durations.append(int(arg.strip()))
            continue
        if kind == "photo":
            if not number:
                raise ContractError("у фото нужен номер: {{photo1}}, {{photo2}}")
            n = int(number)
            if n > max_photos:
                raise ContractError(
                    "эта модель принимает одно фото: только {{photo1}} (первый кадр)"
                    if max_photos == 1
                    else "эта модель принимает два фото: photo1 — первый кадр, photo2 — последний"
                    if image_mode == "first_frame"
                    else f"эта модель принимает не больше {max_photos} фото"
                )
            key = f"photo{n}"
            label = _label(arg, f"Фото {n}") if sep else None
            if n == 1 and "?" in flags:
                raise ContractError("первое фото обязательное: {{photo1}} без «?»")
            if n not in photos:
                photos[n] = label or ""
                photo_flags[n] = flags
                order.append(key)
            elif flags and photo_flags[n] != flags:
                raise ContractError(f"у {{{{{key}}}}} разные флаги")
            elif label and photos[n] and photos[n] != label:
                raise ContractError(f"у {{{{{key}}}}} разные подписи")
            elif label:
                photos[n] = label
            continue
        if number == "1":
            raise ContractError(f"первая переменная пишется без номера: {{{{{kind}}}}}")
        key = kind + number
        if kind == "text":
            head, colon, tail = arg.rpartition(":")
            if sep and colon and tail.strip().isdigit():
                limit = int(tail.strip())
                if not 1 <= limit <= TEXT_MAX_LENGTH:
                    raise ContractError(f"лимит {{{{{key}}}}}: от 1 до {TEXT_MAX_LENGTH} символов")
                if text_max.setdefault(key, limit) != limit:
                    raise ContractError(f"у {{{{{key}}}}} разные лимиты")
                arg = head
            label = _label(arg, "Текст") if sep else None
            if key not in texts:
                texts[key] = label
                order.append(key)
            elif label and texts[key] and texts[key] != label:
                raise ContractError(f"у {{{{{key}}}}} разные подписи")
            elif label:
                texts[key] = label
            continue
        # choice
        if key not in choices:
            choices[key] = None
            order.append(key)
        if sep:
            if choices[key] is not None:
                raise ContractError(f"варианты {{{{{key}}}}} заданы дважды")
            head, colon, tail = arg.partition(":")
            if colon and "|" not in head and "=" not in head:
                choices[key] = (_label(head, "Выберите вариант"), _options(key, tail))
            else:
                choices[key] = ("Выберите вариант", _options(key, arg))

    if photo:
        # Фото-шаблон: результат — одна картинка, длительности нет.
        if durations:
            raise ContractError("у фото нет длительности: уберите {{duration:N}}")
        if not photos:
            raise ContractError("фото-шаблону нужно хотя бы одно фото клиента: {{photo1}}")
        duration = 0
    elif len(durations) != 1:
        raise ContractError(
            "нужна ровно одна длительность {{duration:N}}"
            if not durations
            else "длительность {{duration:N}} указана несколько раз"
        )
    else:
        duration = durations[0]
    if not photo and duration < 1:
        raise ContractError("длительность — целое число секунд больше нуля")
    if photos and sorted(photos) != list(range(1, len(photos) + 1)):
        raise ContractError("фото нумеруются подряд: сначала {{photo1}}, потом {{photo2}}")
    for kind, used, limit in (("text", texts, MAX_TEXTS), ("choice", choices, MAX_CHOICES)):
        numbers = sorted(1 if k == kind else int(k[len(kind) :]) for k in used)
        if any(n > limit for n in numbers):
            raise ContractError(f"{kind}: не больше {limit}, номера подряд")
        if numbers and numbers != list(range(1, len(numbers) + 1)):
            raise ContractError(f"{kind} нумеруются подряд: {kind}, {kind}2, {kind}3…")
        if len(numbers) > limit:
            raise ContractError(f"{kind}: не больше {limit}")
    for key, spec in choices.items():
        if spec is None:
            raise ContractError(f"у {{{{{key}}}}} нет вариантов: {{{{{key}:Лес|Море}}}}")

    defs: list[dict[str, object]] = []
    for key in order:
        if key.startswith("photo"):
            n = int(key[5:])
            default = "Ваше фото" if len(photos) == 1 else f"Фото {n}"
            item: dict[str, object] = {"type": "photo", "key": key, "label": photos[n] or default}
            if "?" in photo_flags[n]:
                item["required"] = False
            if "+" in photo_flags[n]:
                item["group"] = True
            defs.append(item)
        elif key in texts:
            defs.append(
                {
                    "type": "text",
                    "key": key,
                    "label": texts[key] or ("Текст" if key == "text" else f"Текст {key[4:]}"),
                    "min_len": 1,
                    "max_len": text_max.get(key, TEXT_MAX_LENGTH),
                }
            )
        else:
            spec = choices[key]
            assert spec is not None
            defs.append({"type": "choice", "key": key, "label": spec[0], "options": spec[1]})

    def replace(match: re.Match[str]) -> str:
        name = match[1].strip().partition(":")[0].strip()
        if name == "duration":
            return ""
        if name.startswith("photo"):
            n = int(name[5:].rstrip("?+"))
            if "?" in photo_flags[n]:
                return ""
            return PHOTO_TEXT[n] if image_mode == "first_frame" else f"image {n}"
        return "{" + name + "}"

    prompt = TOKEN.sub(replace, source)
    prompt = re.sub(r"[ \t]{2,}", " ", prompt)
    prompt = re.sub(r"[ \t]+\n", "\n", prompt).strip()
    if len(prompt) > 4000:
        raise ContractError("промт длиннее 4000 символов")
    parsed = catalog_fields.validate_admin(defs)
    catalog_fields.check(prompt, catalog_fields.parse(parsed))
    return Compiled(prompt=prompt, fields=parsed, duration_s=duration, photos=len(photos))
