"""Пожелания клиента: до двух образов из каталога вместо слотов стандартной восьмёрки."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.infrastructure.razbor import techniques

log = logging.getLogger(__name__)

ASSETS = Path(__file__).parent / "assets" / "catalog"
WISH_KEY = "wish"
MAX_WISHES = 2
MAX_LEN = 200

# Семейства, если клиент пишет общее слово, а не точное имя из каталога.
FAMILIES = {
    "blonde": "blonde",
    "blond": "blonde",
    "блонд": "blonde",
    "блондинка": "blonde",
    "блондинистый": "blonde",
    "осветление": "blonde",
    "осветлить": "blonde",
    "осветлиться": "blonde",
    "платина": "blonde",
    "платиновый": "blonde",
    "platinum": "blonde",
    "рыжий": "red",
    "рыжая": "red",
    "медь": "red",
    "медный": "red",
    "медная": "red",
    "ауберн": "red",
    "brunette": "brown",
    "брюнет": "brown",
    "брюнетка": "brown",
    "шатен": "brown",
    "шатенка": "brown",
    "каштан": "brown",
    "каштановый": "brown",
    "шоколад": "brown",
    "шоколадный": "brown",
    "русый": "brown",
    "русая": "brown",
    "чёрный": "black",
    "черный": "black",
    "чёрная": "black",
    "черная": "black",
}

# Короткие слова, которым нужен один слот по умолчанию, если не уточнили фасон.
CUT_DEFAULTS = {
    "каре": "bob_chin_blunt",
    "боб": "bob_chin_blunt",
    "bob": "bob_chin_blunt",
    "пикси": "pixie_classic",
    "pixie": "pixie_classic",
    "шегги": "shag_medium",
    "шег": "shag_medium",
    "shag": "shag_medium",
    "каскад": "cascade",
    "cascade": "cascade",
}

TECH_SYNONYMS = {
    "эйртач": "airtouch",
    "айртач": "airtouch",
    "airtouch": "airtouch",
    "балаяж": "soft_balayage",
    "balayage": "soft_balayage",
    "бэбилайтс": "babylights",
    "бебилайтс": "babylights",
    "babylights": "babylights",
    "шатуш": "shatush",
    "shatush": "shatush",
    "money piece": "money_piece",
    "мани пис": "money_piece",
    "пряди у лица": "money_piece",
}


@dataclass(frozen=True)
class Wish:
    cut_id: str | None = None
    shade_id: str | None = None
    shade_family: str | None = None
    technique_id: str | None = None

    def empty(self) -> bool:
        return not any((self.cut_id, self.shade_id, self.shade_family, self.technique_id))


def _norm(text: str) -> str:
    text = text.lower().replace("ё", "е")
    return re.sub(r"[^a-zа-я0-9]+", " ", text).strip()


def _load(name: str) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads((ASSETS / name).read_text(encoding="utf-8"))
    return data


_SUFFIXES = ("ами", "ах", "ою", "ом", "ой", "ов", "ка", "ке", "а", "у", "е", "ы", "и")


def _suffix_ok(rest: str) -> bool:
    return rest in {"", *_SUFFIXES}


def _levenshtein(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    prev = list(range(len(right) + 1))
    for i, ca in enumerate(left, start=1):
        cur = [i]
        for j, cb in enumerate(right, start=1):
            ins, delete, sub = cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + (ca != cb)
            cur.append(min(ins, delete, sub))
        prev = cur
    return prev[-1]


def _typo_ok(left: str, right: str) -> bool:
    """Опечатка: 1 символ при длине от 5, 2 при длине от 6. Первую букву не путаем."""
    if left == right or not left or not right or left[0] != right[0]:
        return False
    if abs(len(left) - len(right)) > 2:
        return False
    n = min(len(left), len(right))
    if n < 5:
        return False
    limit = 1 if n < 6 else 2
    dist = _levenshtein(left, right)
    return 0 < dist <= limit


def _stem_variants(word: str) -> list[str]:
    out = [word]
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 4:
            stem = word[: -len(suf)]
            if stem not in out:
                out.append(stem)
    return out


def _close_in(hay: str, needle: str) -> bool:
    """Имя каталога почти как в фразе: опечатка или окончание плюс опечатка."""
    if not needle or len(needle) < 5:
        return False
    if _typo_ok(hay, needle):
        return True
    needles = needle.split()
    words = hay.split()
    if len(needles) == 1:
        return any(_typo_ok(stem, needle) for w in words for stem in _stem_variants(w))
    width = len(needles)
    for i in range(len(words) - width + 1):
        window = words[i : i + width]
        if all(
            any(stem == need or _typo_ok(stem, need) for stem in _stem_variants(window[j]))
            for j, need in enumerate(needles)
        ):
            return True
    return False


def _find_in(hay: str, needle: str) -> bool:
    """Имя каталога встречается в фразе целиком или с коротким русским окончанием."""
    if not needle or len(needle) < 3:
        return False
    if needle in hay.split():
        return True
    for m in re.finditer(re.escape(needle), hay):
        if m.start() > 0 and hay[m.start() - 1].isalnum():
            continue
        rest = hay[m.end() :]
        nxt = re.match(r"[a-zа-я]*", rest)
        if _suffix_ok(nxt.group(0) if nxt else ""):
            return True
    return False


def _family_of(shade_id: str) -> str | None:
    if "blonde" in shade_id or shade_id == "platinum":
        return "blonde"
    if any(part in shade_id for part in ("copper", "auburn", "cherry")):
        return "red"
    if any(part in shade_id for part in ("black", "espresso")):
        return "black"
    if any(
        part in shade_id for part in ("brown", "brunette", "chocolate", "chestnut", "teak", "maple")
    ):
        return "brown"
    return None


def _catalogs() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    return _load("haircuts.json"), _load("hair-colors.json"), list(techniques.TECH)


def _item_score(hay: str, name: str) -> int:
    """Насколько имя подходит к фразе: полное имя в тексте или фраза внутри имени."""
    n = _norm(name)
    if not n or len(n) < 3:
        return 0
    if _find_in(hay, n):
        return len(n)
    if len(hay) >= 6 and _find_in(n, hay):
        return len(hay)
    words = [w for w in hay.split() if len(w) >= 3]
    if len(words) >= 2 and all(_find_in(n, w) for w in words):
        return sum(len(w) for w in words)
    if _close_in(hay, n):
        return max(len(n) - 2, 3)
    return 0


def _best_named(
    hay: str, items: list[dict[str, Any]], extra: dict[str, str]
) -> tuple[str | None, int]:
    """Самое длинное совпадение имени, id или синонима."""
    best_id: str | None = None
    best_len = 0
    for raw, ident in extra.items():
        score = _item_score(hay, raw)
        if score > best_len:
            best_len = score
            best_id = ident
    for item in items:
        for raw in (str(item.get("name_ru") or ""), str(item.get("id") or "").replace("_", " ")):
            score = _item_score(hay, raw)
            if score > best_len:
                best_len = score
                best_id = str(item["id"])
    return best_id, best_len


def parse_wishes(text: str) -> list[Wish]:
    """До двух понятных запросов. Чужое (платье, звезда) отбрасываем."""
    raw = (text or "").strip()[:MAX_LEN]
    if not raw:
        return []
    cuts, colors, techs = _catalogs()
    out: list[Wish] = []
    for part in re.split(r"[,;/\n]+", raw):
        hay = _norm(part)
        if not hay:
            continue
        cut_id, _cut_len = _best_named(hay, cuts, CUT_DEFAULTS)
        # Общее «каре» без более длинного фасона уже закрыто CUT_DEFAULTS.
        shade_id, shade_len = _best_named(hay, colors, {})
        family: str | None = None
        fam_len = 0
        for word, fam in FAMILIES.items():
            n = _norm(word)
            if (_find_in(hay, n) or _close_in(hay, n)) and len(n) > fam_len:
                family, fam_len = fam, len(n)
        # Точное имя оттенка важнее семейства («пепельный блонд» > «блонд»).
        if shade_id and shade_len >= fam_len and shade_len >= 5:
            family = None
        elif family:
            shade_id = None
        tech_id, _ = _best_named(hay, techs, TECH_SYNONYMS)
        wish = Wish(cut_id=cut_id, shade_id=shade_id, shade_family=family, technique_id=tech_id)
        if not wish.empty():
            out.append(wish)
        if len(out) >= MAX_WISHES:
            break
    return out


def wish_text(inputs: list[list[str]] | None, snapshot: dict[str, Any] | None) -> str:
    """Достаёт текст поля wish из снимка заказа."""
    fields = (snapshot or {}).get("fields") if isinstance(snapshot, dict) else None
    label = None
    if isinstance(fields, list):
        for field in fields:
            if isinstance(field, dict) and field.get("key") == WISH_KEY:
                label = field.get("label")
                break
    if label:
        for pair in inputs or []:
            if len(pair) >= 2 and pair[0] == label:
                return str(pair[1]).strip()
    return ""


def _shade_dict(color: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": color["id"],
        "name": color["name_ru"],
        "hex": color["hex"],
        "level": int(color["level"]),
        "note": color.get("note", ""),
    }


def _cut_dict(cut: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": cut["id"],
        "name": cut["name_ru"],
        "length": cut["length"],
        "description": cut.get("description", ""),
        "why": cut.get("why", ""),
    }


def _tech_dict(tech: dict[str, Any]) -> dict[str, Any]:
    return {"id": tech["id"], "name": tech["name_ru"], "note": tech.get("note", "")}


def _allowed_ids(color_type_id: str | None) -> set[str]:
    if not color_type_id:
        return set()
    for item in _load("color-types.json"):
        if item.get("id") == color_type_id:
            return set(item.get("hair_shade_ids") or [])
    return set()


def _pick_shade(
    wish: Wish, colors: list[dict[str, Any]], allowed: set[str], level: int | None
) -> tuple[dict[str, Any] | None, bool]:
    """Возвращает оттенок и флаг: не из списка цветотипа."""
    if wish.shade_id:
        color = next((c for c in colors if c["id"] == wish.shade_id), None)
        if color is None:
            return None, False
        return color, bool(allowed) and color["id"] not in allowed
    if not wish.shade_family:
        return None, False
    in_family = [c for c in colors if _family_of(c["id"]) == wish.shade_family]
    preferred = [c for c in in_family if not allowed or c["id"] in allowed]
    pool = preferred or in_family
    if not pool:
        return None, False
    if isinstance(level, int):
        pool = sorted(pool, key=lambda c: abs(int(c["level"]) - level))
    mismatch = not preferred and bool(allowed)
    return pool[0], mismatch


def _pick_tech(shade: dict[str, Any], wished: str | None) -> dict[str, Any]:
    if wished and wished in techniques.BY_ID:
        tech = techniques.BY_ID[wished]
        if techniques._fits(tech, shade):
            return tech
    picked = techniques.pick([shade])
    return picked[0] if picked else techniques.TECH[0]


def _matches(look: dict[str, Any], wish: Wish) -> bool:
    if wish.cut_id and look.get("cut", {}).get("id") != wish.cut_id:
        return False
    shade_id = look.get("shade", {}).get("id")
    if wish.shade_id and shade_id != wish.shade_id:
        return False
    if wish.shade_family and _family_of(str(shade_id or "")) != wish.shade_family:
        return False
    if wish.technique_id and look.get("technique", {}).get("id") != wish.technique_id:
        return False
    return not wish.empty()


def _replace_index(looks: list[dict[str, Any]], wish: Wish, taken: set[int]) -> int:
    """Слот, который меньше всего жалко отдать: дубли стрижки, близкий уровень, ближе к концу."""
    scores: list[tuple[tuple[int, int, int], int]] = []
    cut_counts: dict[str, int] = {}
    for look in looks:
        cid = str(look.get("cut", {}).get("id") or "")
        cut_counts[cid] = cut_counts.get(cid, 0) + 1
    for i, look in enumerate(looks):
        if i in taken:
            continue
        cid = str(look.get("cut", {}).get("id") or "")
        dup = cut_counts.get(cid, 1)
        level = look.get("shade", {}).get("level")
        closeness = 0
        if wish.shade_id or wish.shade_family:
            # Близкий уровень — слабый плюс, не главный критерий.
            closeness = (
                -abs(int(level) - 8)
                if isinstance(level, int) and wish.shade_family == "blonde"
                else 0
            )
        # Больше дублей и больший индекс — выше шанс замены. Первый рекомендованный бережём.
        scores.append(((dup, closeness, i), i))
    scores.sort(reverse=True)
    return scores[0][1] if scores else 0


def resolve_wishes(
    text: str,
    *,
    color_type_id: str | None = None,
    hair_level: int | None = None,
    complete: Callable[[str], tuple[dict[str, Any] | None, int]] | None = None,
) -> tuple[list[Wish], int]:
    """Сначала нейронка, если её дали; иначе или при пустом ответе — словарь с опечатками."""
    fallback = parse_wishes(text)
    if complete is None:
        return fallback, 0
    from app.infrastructure.razbor.wish_llm import ask_wishes

    try:
        wishes, cost = ask_wishes(
            text,
            color_type_id=color_type_id,
            hair_level=hair_level,
            complete=complete,
        )
    except Exception:
        log.warning("wish llm failed, fallback to dictionary", exc_info=True)
        return fallback, 0
    if wishes:
        return wishes, cost
    return fallback, cost


def apply_wishes(
    looks: list[dict[str, Any]],
    text: str,
    *,
    color_type_id: str | None = None,
    hair_level: int | None = None,
    wishes: list[Wish] | None = None,
) -> list[dict[str, Any]]:
    """Подменяет 1–2 слота или только помечает, если запрос уже есть в восьмёрке."""
    if wishes is None:
        wishes = parse_wishes(text)
    if not looks or not wishes:
        return looks
    cuts, colors, _techs = _catalogs()
    cuts_by = {c["id"]: c for c in cuts}
    allowed = _allowed_ids(color_type_id)
    out = [deepcopy(lk) for lk in looks]
    taken: set[int] = set()
    for wish in wishes:
        found = next((i for i, lk in enumerate(out) if i not in taken and _matches(lk, wish)), None)
        if found is not None:
            out[found]["requested"] = True
            taken.add(found)
            continue
        idx = _replace_index(out, wish, taken)
        base = out[idx]
        shade_src, mismatch = _pick_shade(wish, colors, allowed, hair_level)
        if shade_src is None:
            base_id = base.get("shade", {}).get("id")
            shade_src = next((c for c in colors if c["id"] == base_id), None)
            mismatch = False
        cut_src = cuts_by.get(wish.cut_id) if wish.cut_id else None
        if shade_src is None and cut_src is None and not wish.technique_id:
            continue
        look = deepcopy(base)
        if cut_src is not None:
            look["cut"] = _cut_dict(cut_src)
        if shade_src is not None and (wish.shade_id or wish.shade_family):
            look["shade"] = _shade_dict(shade_src)
            look["technique"] = _tech_dict(_pick_tech(shade_src, wish.technique_id))
            if mismatch:
                look["requested_mismatch"] = True
        elif wish.technique_id and wish.technique_id in techniques.BY_ID:
            # Только техника: оставляем оттенок слота, если техника к нему подходит.
            current = next((c for c in colors if c["id"] == look.get("shade", {}).get("id")), None)
            if current is not None:
                look["technique"] = _tech_dict(_pick_tech(current, wish.technique_id))
        look["requested"] = True
        out[idx] = look
        taken.add(idx)
    return out
