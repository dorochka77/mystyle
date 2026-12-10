"""Образы и гайд по макияжу: собираются из каталогов по цветотипу и форме лица, без вызовов модели.

Не хранятся в отчёте, а добавляются при показе, поэтому появляются и в старых разборах.
"""

import json
import re
from copy import deepcopy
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



SHAPE_IN_TEXT = {
    "oval": "для овального лица",
    "round": "для круглого лица",
    "square": "для квадратного лица",
    "heart": "для сердцевидного лица",
    "diamond": "для ромбовидного лица",
    "oblong": "для вытянутого лица",
}
COLOR_IN_TEXT = {
    "light_spring": "светлой весны",
    "warm_spring": "тёплой весны",
    "bright_spring": "яркой весны",
    "light_summer": "светлого лета",
    "cool_summer": "холодного лета",
    "soft_summer": "мягкого лета",
    "soft_autumn": "мягкой осени",
    "warm_autumn": "тёплой осени",
    "deep_autumn": "тёмной осени",
    "deep_winter": "тёмной зимы",
    "cool_winter": "холодной зимы",
    "bright_winter": "яркой зимы",
}
CLOTHING_RU = {
    "v_neck": "V-образный вырез",
    "collared_shirt": "рубашка с воротником",
    "aviator": "авиаторы",
    "round": "круглые очки",
    "leather_watch": "часы на кожаном ремешке",
    "scarf": "шарф",
    "crew_neck": "круглый вырез",
    "turtleneck": "водолазка",
    "square_neck": "квадратный вырез",
    "boat_neck": "вырез «лодочка»",
}

CARE_GOALS = {
    "oval": "Чистая линия роста и аккуратная челюсть собирают лицо.",
    "round": "Короткие виски и чёткая линия челюсти вытягивают лицо.",
    "square": "Мягкий уход без жёсткого контура, челюсть не подчёркиваем.",
    "heart": "Аккуратные виски и спокойная линия у подбородка уравновешивают лоб.",
    "diamond": "Мягкая линия роста и ухоженные скулы, без резких углов.",
    "oblong": "Не удлиняй лицо бородой: короткая щетина по челюсти.",
}


def _replace_ids(text: str, mapping: dict[str, str]) -> str:
    for key, ru in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf"\b{re.escape(key)}\b", ru, text)
    return text


def _ru_reason(text: object) -> str:
    if not isinstance(text, str):
        return ""
    return _replace_ids(_replace_ids(text, COLOR_IN_TEXT), SHAPE_IN_TEXT)


def _ru_clothing(values: object) -> list[str]:
    if not isinstance(values, list):
        return []
    out = []
    for item in values:
        if not isinstance(item, str):
            continue
        out.append(CLOTHING_RU.get(item, item))
    return out


def care(type_id: str, shape_id: str, color_name: str) -> dict[str, Any]:
    """Уход за лицом вместо гайда по макияжу: шаги, зоны на схеме лица, утро, вечер, неделя."""
    undertone = ""
    if "осен" in color_name.lower() or "весн" in color_name.lower():
        undertone = "тёплая"
    elif "лет" in color_name.lower() or "зим" in color_name.lower():
        undertone = "прохладная"
    moist = "Лёгкий крем."
    if undertone == "тёплая":
        moist = f"Лёгкий крем. Кожа {color_name.lower()} тёплая, пересушенная выглядит тускло."
    elif undertone == "прохладная":
        moist = f"Лёгкий крем. У {color_name.lower()} кожа спокойная, пересушенная выглядит серой."
    steps = [
        {
            "id": "cleanse",
            "name": "Очищение",
            "note": "Мягкий гель без сульфатов, утром и вечером. Не до скрипа.",
        },
        {"id": "moist", "name": "Увлажнение", "note": moist},
        {"id": "spf", "name": "Защита", "note": "SPF 30 каждый день, даже если пасмурно."},
        {
            "id": "shave",
            "name": "После бритья",
            "note": "Бальзам без спирта. Спиртовой лосьон сушит кожу.",
        },
        {
            "id": "brows",
            "name": "Брови и виски",
            "note": "Убери лишнее между бровями и подровняй виски.",
        },
    ]
    placement = [
        {"name": "Линия роста", "text": "Ровный край волос и аккуратные виски."},
        {"name": "Щёки", "text": "Увлажняющий крем, без ежедневного скраба."},
        {"name": "Зона бритья", "text": "После бритья бальзам без спирта."},
        {"name": "Челюсть", "text": "Если носишь бороду, короткая щетина по контуру."},
    ]
    routines = [
        {
            "id": "morning",
            "title": "Утро",
            "steps": [
                "Умойся мягким гелем.",
                "Лёгкий увлажняющий крем.",
                "SPF 30.",
                "Причеши брови.",
            ],
        },
        {
            "id": "evening",
            "title": "Вечер",
            "steps": [
                "Смой SPF и пыль.",
                "Крем чуть плотнее утреннего.",
                "Если брился, бальзам без спирта.",
            ],
        },
        {
            "id": "week",
            "title": "Раз в неделю",
            "steps": [
                "Мягкий пилинг один раз.",
                "Подровняй виски и линию роста.",
                "Проверь, не сушит ли кожу текущее средство.",
            ],
        },
    ]
    return {
        "steps": steps,
        "goal": CARE_GOALS.get(shape_id, CARE_GOALS["oval"]),
        "placement": placement,
        "routines": routines,
    }


def russianize(report: dict[str, Any]) -> dict[str, Any]:
    """Английские id в причинах и одежде заменяем русскими словами. Старые отчёты тоже."""
    out = deepcopy(report)
    for key in ("haircuts", "haircuts_avoid", "hair_colors", "beards"):
        items = out.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("reason"), str):
                item["reason"] = _ru_reason(item["reason"])
    clothing = out.get("clothing")
    if isinstance(clothing, dict):
        clothing = dict(clothing)
        for key in ("necklines", "glasses", "earrings", "accessories"):
            if key in clothing:
                clothing[key] = _ru_clothing(clothing.get(key))
        out["clothing"] = clothing
    return out


def with_style_guide(report: dict[str, Any]) -> dict[str, Any]:
    """Копия отчёта с образами и макияжем. Если цветотип неизвестен, отчёт не меняется."""
    color = report.get("color_type")
    face = report.get("face_shape")
    type_id = color.get("id") if isinstance(color, dict) else None
    types = {c["id"]: c for c in _json("color-types.json")}
    if not isinstance(type_id, str) or type_id not in types:
        return russianize(report)
    shape_id = face.get("id") if isinstance(face, dict) else ""
    out = russianize(report)
    out["outfits"] = outfits(types[type_id])
    shape = shape_id if isinstance(shape_id, str) else ""
    if report.get("gender") == "male":
        out["care"] = care(type_id, shape, str(types[type_id].get("name_ru", "")))
    else:
        mk = makeup(type_id, shape)
        if mk:
            out["makeup"] = mk
    return out
