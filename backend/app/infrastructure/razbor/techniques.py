"""Модная техника окрашивания к каждому из трёх оттенков. Считаем кодом по каталогу, без
нейросети: техника зависит от светлоты оттенка и подтона, у трёх оттенков техники разные."""

import json
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).parent / "assets" / "catalog"
TECH: list[dict[str, Any]] = json.loads(
    (ASSETS / "hair-techniques.json").read_text(encoding="utf-8")
)
BY_ID = {t["id"]: t for t in TECH}

# Чем светлее оттенок, тем тоньше и светлее техника; тёмным идёт блеск и глубина.
PREF: dict[str, list[str]] = {
    "dark": ["color_drenching", "tone_on_tone", "money_piece", "tortoiseshell"],
    "mid": ["soft_balayage", "tortoiseshell", "shatush", "money_piece", "tone_on_tone"],
    "light": ["airtouch", "soft_balayage", "money_piece", "shatush", "babylights"],
    "blonde": ["babylights", "airtouch", "money_piece", "tone_on_tone"],
}


def _band(level: int) -> str:
    if level <= 3:
        return "dark"
    if level <= 5:
        return "mid"
    if level <= 7:
        return "light"
    return "blonde"


def _fits(tech: dict[str, Any], shade: dict[str, Any]) -> bool:
    level = int(shade["level"])
    warm = str(shade.get("undertone", "")).startswith("тёпл")
    return tech["min_level"] <= level <= tech["max_level"] and (warm or not tech["warm_only"])


def pick(shades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Для каждого оттенка (в том же порядке) техника из каталога, без повторов."""
    used: set[str] = set()
    out: dict[int, dict[str, Any]] = {}
    order = sorted(range(len(shades)), key=lambda i: -int(shades[i]["level"]))
    for i in order:
        shade = shades[i]
        prefs = PREF[_band(int(shade["level"]))] + [t["id"] for t in TECH]
        tid = next(
            (t for t in prefs if t not in used and _fits(BY_ID[t], shade)),
            "tone_on_tone",
        )
        used.add(tid)
        out[i] = BY_ID[tid]
    return [out[i] for i in range(len(shades))]
