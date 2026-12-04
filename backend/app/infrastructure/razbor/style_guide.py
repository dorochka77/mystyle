"""Образы и гайд по макияжу: собираются из каталогов по цветотипу и форме лица, без вызовов модели.

Не хранятся в отчёте, а добавляются при показе, поэтому появляются и в старых разборах.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).parent / "assets" / "catalog"

GARMENTS = {
    "jacket": "Жакет",
    "top": "Топ",
    "shirt": "Рубашка",
    "pants": "Брюки",
    "skirt": "Юбка",
    "dress": "Платье",
    "shoes": "Обувь",
    "bag": "Сумка",
    "scarf": "Платок",
}


@cache
def _json(name: str) -> Any:
    return json.loads((ASSETS / name).read_text(encoding="utf-8"))


def _low(name: str) -> str:
    return name[:1].lower() + name[1:]


def _undertone(ctype: dict[str, Any]) -> str:
    u = str(ctype.get("undertone", ""))
    if u.startswith("тёпл"):
        return "тёплый"
    if u.startswith("холод"):
        return "холодный"
    return "нейтральный"


def _contrast_note(ctype: dict[str, Any]) -> str:
    c = str(ctype.get("contrast", ""))
    if c.startswith("низк"):
        return "Вещи близки по светлоте, как и черты лица, поэтому образ выглядит цельным."
    if c.startswith("средн"):
        return "Умеренный контраст светлого и тёмного повторяет контраст лица."
    return "Чёткий контраст светлого и тёмного держит яркость внешности."


def _item(kind: str, color: dict[str, Any]) -> dict[str, str]:
    return {"kind": kind, "name": GARMENTS[kind], "color": color["name_ru"], "hex": color["hex"]}


def outfits(ctype: dict[str, Any]) -> list[dict[str, Any]]:
    """Три образа: работа, каждый день, вечер. База и акценты выбраны вручную в outfits.json."""
    plan = _json("outfits.json").get(ctype.get("id"))
    pal = {p["name_ru"]: p for p in ctype.get("palette", []) if isinstance(p, dict)}
    if plan is None or any(n not in pal for n in plan["base"] + plan["accents"]):
        return []
    dark, mid, light = (pal[n] for n in plan["base"])
    a0, a1, a2, a3 = (pal[n] for n in plan["accents"])
    contrast = _contrast_note(ctype)
    tone = _undertone(ctype)
    return [
        {
            "id": "work",
            "occasion": "Работа",
            "title": "Деловой образ",
            "items": [
                _item("jacket", dark),
                _item("top", light),
                _item("pants", mid),
                _item("shoes", dark),
                _item("bag", a1),
                _item("scarf", a2),
            ],
            "why": f"База из цветов «{_low(dark['name_ru'])}» и «{_low(light['name_ru'])}» "
            f"заменяет привычный чёрно-серый офис. {contrast}",
        },
        {
            "id": "daily",
            "occasion": "Каждый день",
            "title": "Город и выходные",
            "items": [
                _item("shirt", a1),
                _item("skirt", a3),
                _item("shoes", mid),
                _item("bag", light),
                _item("scarf", a2),
            ],
            "why": f"«{a1['name_ru']}» у лица подчёркивает {tone} подтон кожи, "
            f"а «{_low(a3['name_ru'])}» из той же гаммы поддерживает его.",
        },
        {
            "id": "evening",
            "occasion": "Вечер",
            "title": "Вечерний выход",
            "items": [
                _item("dress", a0),
                _item("jacket", light),
                _item("shoes", dark),
                _item("bag", a2),
            ],
            "why": f"«{a0['name_ru']}» в главной роли: самый выразительный цвет палитры "
            "освещает лицо, остальное в спокойных тонах.",
        },
    ]


def makeup(type_id: str, shape_id: str) -> dict[str, Any] | None:
    cat = _json("makeup.json")
    t = cat["types"].get(type_id)
    if t is None:
        return None
    shades = [
        {
            "id": z["id"],
            "name": z["name_ru"],
            "note": t[z["id"]]["note"],
            "colors": [{"name": n, "hex": h} for n, h in t[z["id"]]["colors"]],
        }
        for z in cat["zones"]
    ]
    names = {z["id"]: [_low(c["name"]) for c in z["colors"]] for z in shades}
    words = {
        "base": names["base"][1],
        "blush": names["blush"][0],
        **{f"eyes{i}": n for i, n in enumerate(names["eyes"])},
        **{f"lips{i}": n for i, n in enumerate(names["lips"])},
        **{f"brows{i}": n for i, n in enumerate(names["brows"])},
    }
    looks = [
        {"id": lk["id"], "title": lk["title"], "steps": [s.format(**words) for s in lk["steps"]]}
        for lk in cat["looks"]
    ]
    shape = cat["shapes"].get(shape_id) or cat["shapes"]["oval"]
    place = [
        {"zone": "brows", "name": "Брови", "text": shape["brows"]},
        {"zone": "blush", "name": "Румяна", "text": shape["blush"]},
        {"zone": "contour", "name": "Скулы", "text": shape["contour"]},
        {"zone": "lips", "name": "Губы", "text": shape["lips"]},
    ]
    return {"shades": shades, "goal": shape["goal"], "placement": place, "looks": looks}


def with_style_guide(report: dict[str, Any]) -> dict[str, Any]:
    """Копия отчёта с образами и макияжем. Если цветотип неизвестен, отчёт не меняется."""
    color = report.get("color_type")
    face = report.get("face_shape")
    type_id = color.get("id") if isinstance(color, dict) else None
    types = {c["id"]: c for c in _json("color-types.json")}
    if not isinstance(type_id, str) or type_id not in types:
        return report
    shape_id = face.get("id") if isinstance(face, dict) else ""
    out = dict(report)
    out["outfits"] = outfits(types[type_id])
    if report.get("gender") != "male":
        mk = makeup(type_id, shape_id if isinstance(shape_id, str) else "")
        if mk:
            out["makeup"] = mk
    return out
