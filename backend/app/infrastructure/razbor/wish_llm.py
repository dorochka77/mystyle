"""Отдельный текстовый вызов RouterAI: пожелание клиента в 1–2 позиции каталога."""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Callable
from typing import Any

import httpx

from app.infrastructure.razbor.wishes import Wish, _catalogs, _family_of

log = logging.getLogger(__name__)

MODEL = "qwen/qwen3.7-flash"
BASE_URL = "https://routerai.ru/api/v1/chat/completions"
FAMILIES = ("blonde", "red", "brown", "black")
CompleteFn = Callable[[str], tuple[dict[str, Any] | None, int]]


class WishLlmError(Exception):
    """Ответ модели нельзя разобрать, нужен словарный запасной путь."""


def _lines(items: list[dict[str, Any]]) -> str:
    return "\n".join(f"{item['id']} — {item.get('name_ru') or item['id']}" for item in items)


def build_prompt(text: str, color_type_id: str | None, hair_level: int | None) -> str:
    cuts, colors, techs = _catalogs()
    ctype = color_type_id or "не указан"
    level = str(hair_level) if isinstance(hair_level, int) else "не указан"
    return (
        "Разбери пожелание клиентки к разбору причёски. Нужно сопоставить текст с каталогом, "
        "а не придумывать новые стрижки или цвета.\n\n"
        f"Стрижки (id — название):\n{_lines(cuts)}\n\n"
        f"Оттенки (id — название):\n{_lines(colors)}\n\n"
        f"Техники (id — название):\n{_lines(techs)}\n\n"
        "Семейства оттенков: blonde, red, brown, black.\n\n"
        "Правила:\n"
        '- Верни только JSON вида {"wishes": [...]}, максимум два элемента.\n'
        "- У каждого элемента поля cut_id, shade_id, shade_family, technique_id: строка из "
        "каталога или null. Можно заполнить только часть полей.\n"
        "- Стрижка и цвет в одной фразе без запятой («каскад и блонд») — один образ.\n"
        "- Два запроса через запятую, точку с запятой или слэш — два образа.\n"
        "- Опечатки и разговорную речь поправь к ближайшему имени из каталога.\n"
        "- Чужое (платье, звезда, одежда, возраст) не включай.\n"
        '- Если в каталоге ничего не узнала, верни {"wishes": []}.\n'
        "- Не выдумывай id вне списка.\n"
        "- Точное имя оттенка («пепельный блонд») пиши в shade_id, shade_family оставь null.\n"
        "- Общее слово («блонд», «рыжий») пиши в shade_family, shade_id оставь null.\n\n"
        f"Цветотип: {ctype}\n"
        f"Уровень светлоты волос сейчас: {level}\n"
        f"Текст пожелания: {text.strip()}"
    )


def _as_id(value: object) -> str | None:
    if value is None or value is False:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"null", "none"}:
        return None
    return text


def validate_payload(payload: dict[str, Any]) -> list[Wish]:
    raw = payload.get("wishes")
    if not isinstance(raw, list):
        raise WishLlmError("missing_wishes")
    cuts, colors, techs = _catalogs()
    cut_ids = {c["id"] for c in cuts}
    shade_ids = {c["id"] for c in colors}
    tech_ids = {t["id"] for t in techs}
    out: list[Wish] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        cut_id = _as_id(item.get("cut_id"))
        shade_id = _as_id(item.get("shade_id"))
        family = _as_id(item.get("shade_family"))
        tech_id = _as_id(item.get("technique_id"))
        if cut_id not in cut_ids:
            cut_id = None
        if shade_id not in shade_ids:
            shade_id = None
        if family not in FAMILIES:
            family = _family_of(shade_id) if shade_id else None
        if family and shade_id:
            # Точный оттенок важнее семейства, как в словарном разборе.
            family = None
        if tech_id not in tech_ids:
            tech_id = None
        wish = Wish(cut_id=cut_id, shade_id=shade_id, shade_family=family, technique_id=tech_id)
        if not wish.empty():
            out.append(wish)
        if len(out) >= 2:
            break
    return out


def ask_wishes(
    text: str,
    *,
    color_type_id: str | None,
    hair_level: int | None,
    complete: CompleteFn,
) -> tuple[list[Wish], int]:
    payload, cost = complete(build_prompt(text, color_type_id, hair_level))
    if payload is None:
        raise WishLlmError("empty_payload")
    return validate_payload(payload), cost


def complete_json(api_key: str, prompt: str) -> tuple[dict[str, Any] | None, int]:
    """Текстовый JSON-ответ модели. Стоимость в копейках, ключ не логируем."""
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    cost = 0
    try:
        response = httpx.post(
            BASE_URL,
            json=body,
            headers={"Authorization": "Bearer " + api_key},
            timeout=45,
        )
        payload = response.json()
        usage = payload.get("usage") if isinstance(payload, dict) else None
        raw_cost = usage.get("cost") if isinstance(usage, dict) else 0
        if isinstance(raw_cost, int | float):
            cost = math.ceil(float(raw_cost) * 100)
        if response.status_code >= 400:
            log.warning("wish llm http %s", response.status_code)
            return None, cost
        content = payload["choices"][0]["message"]["content"]
        data = json.loads(content)
        if not isinstance(data, dict):
            return None, cost
        return data, cost
    except Exception:
        log.warning("wish llm request failed", exc_info=True)
        return None, cost


def make_complete(api_key: str) -> CompleteFn:
    def complete(prompt: str) -> tuple[dict[str, Any] | None, int]:
        return complete_json(api_key, prompt)

    return complete
