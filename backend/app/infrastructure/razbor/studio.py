"""Восемь студийных образов: стрижка, оттенок с модной техникой и лёгкий дневной макияж.

Подбор кодом по каталогам, без нейросети. Нейросеть только рисует картинку по готовому запросу.
"""

from typing import Any

from app.infrastructure.razbor import techniques
from app.infrastructure.razbor.cut_draw import RESTYLE, draw_words

LOOKS = 8

# Сильные версии техник: окрашивание должно быть видно на картинке, корень всегда родной.
STRONG: dict[str, str] = {
    "soft_balayage": "bright hand-painted balayage: clearly visible lighter pieces three to four "
    "shades lighter than the base on the mid-lengths and ends, high contrast yet seamlessly "
    "blended, root stays in the base shade, no stripes",
    "airtouch": "airtouch: luminous gradient made of many fine strands three shades lighter than "
    "the base, soft diffused root, the lengths look clearly lighter and brighter, expensive "
    "multidimensional colour",
    "babylights": "babylights with brightened ends: many fine bright highlights two to three "
    "shades lighter than the base all over, visibly brighter sunlit hair, blended root",
    "money_piece": "bold money piece: bright face-framing front strands four shades lighter than "
    "the base, clearly contrasting, plus a few fine lighter strands through the lengths, blended "
    "at the root",
    "shatush": "shatush: base shade at the root melting into clearly lighter ends three shades "
    "lighter, sun-faded contrast, smooth smoky transition",
    "tone_on_tone": "dimensional tone-on-tone colour: visible lighter and deeper ribbons one to "
    "two shades apart, rich depth and movement, glossy",
    "color_drenching": "colour drenching: rich deep glossy colour from root to tip, mirror-like "
    "shine",
    "tortoiseshell": "tortoiseshell colour: caramel, honey and chocolate ribbons woven together, "
    "clearly visible multi-tonal warmth",
}

# Фасоны спокойные, как в студийных разборах: волосы главные. Цвет одежды берём из палитры
# цветотипа (решение Jaja 11.12: в чёрном и коричневом, которые человеку не идут, не рисуем).
OUTFITS: list[str] = [
    "a soft knit sweater slipping off one shoulder",
    "a tailored blazer over a silk camisole with a soft V neckline",
    "a fitted top with a V neckline",
    "an elegant one-shoulder top",
    "a wrap top with a V neckline",
    "an oversized blazer over a fine top",
    "a silk blouse with an open collar",
    "a structured blazer with a V neckline",
]

MEN_OUTFITS: list[str] = [
    "a fine knit crew-neck sweater",
    "a plain oxford shirt with an open collar",
    "a lightweight overshirt",
    "a plain crew-neck t-shirt",
    "a knit polo",
    "a casual unstructured blazer over a plain t-shirt",
    "a fine merino crew-neck",
    "a plain henley",
]

# Английские названия для запроса к модели: hex она понимает хуже слов.
_NAMES: list[tuple[str, str]] = [
    ("white", "#FFFFFF"),
    ("ivory", "#FFF8E7"),
    ("cream", "#FFF1D6"),
    ("pearl grey", "#E2E2DE"),
    ("light grey", "#C8C8C8"),
    ("warm beige", "#E3C9A0"),
    ("sand", "#D8C3A0"),
    ("camel", "#C19A6B"),
    ("taupe", "#8B7D6B"),
    ("peach", "#FFCBA4"),
    ("apricot", "#F4A970"),
    ("light coral", "#F7A38E"),
    ("coral", "#FF7F50"),
    ("salmon pink", "#F49A8C"),
    ("terracotta", "#C8603C"),
    ("rust", "#A0472A"),
    ("tomato red", "#E1392C"),
    ("true red", "#C8102E"),
    ("raspberry", "#C21E56"),
    ("fuchsia", "#D6338A"),
    ("dusty rose", "#C9909A"),
    ("soft pink", "#F2B8C6"),
    ("powder pink", "#F4D3DA"),
    ("lavender", "#C3B1E1"),
    ("lilac", "#C8A2C8"),
    ("mauve", "#A87C9F"),
    ("plum", "#7D3C6B"),
    ("violet", "#7B4FB0"),
    ("periwinkle", "#9AA6E0"),
    ("sky blue", "#9CCDF0"),
    ("powder blue", "#B7CBD6"),
    ("dusty blue", "#7F9BB3"),
    ("cornflower blue", "#5A80C8"),
    ("royal blue", "#2E4FB8"),
    ("cobalt", "#1F45A0"),
    ("navy", "#1F2E4A"),
    ("light turquoise", "#8FD6CF"),
    ("turquoise", "#30B8B0"),
    ("teal", "#1F7A78"),
    ("mint", "#A8E0C0"),
    ("sage", "#A3B18A"),
    ("light lime", "#C4E08A"),
    ("emerald", "#1F8A5B"),
    ("olive", "#6E7337"),
    ("khaki", "#A39064"),
    ("forest green", "#2F5A3A"),
    ("butter yellow", "#FBE38E"),
    ("golden yellow", "#E8C468"),
    ("mustard", "#C99A2E"),
    ("chocolate", "#5A3A28"),
    ("burgundy", "#6D1F33"),
    ("charcoal", "#3C3C3E"),
    ("black", "#151515"),
]


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def colour_words(hex_: str) -> str:
    """Ближайшее английское название цвета и сам hex: «dusty blue (#7F9BB3)»."""
    r, g, b = _rgb(hex_)
    name = min(
        _NAMES, key=lambda n: sum((x - y) ** 2 for x, y in zip(_rgb(n[1]), (r, g, b), strict=True))
    )[0]
    return f"{name} ({hex_})"


DARKEN = {"color_drenching", "tone_on_tone", "tortoiseshell"}

# Восемь мужских образов: короткие, средние и длинные стрижки вперемешку, а не только короткие.
_LENGTH_ORDER = ("short", "medium", "long", "short", "medium", "long", "short", "medium")
_LENGTH_QUOTA = {"short": 3, "medium": 3, "long": 2}
# Средняя длина, которая правда длиннее короткой стрижки, а не объём на макушке.
_MEDIUM_FIRST = (
    "m_medium_flow",
    "m_surfer",
    "m_messy_fringe",
    "m_bro_flow",
    "m_curly_medium",
    "m_quiff",
)


def _prefs(shade: dict[str, Any]) -> list[str]:
    band = techniques.PREF[techniques._band(int(shade["level"]))]
    return band + [t["id"] for t in techniques.TECH if t["id"] not in band]


def combos(
    shades: list[dict[str, Any]], n: int = LOOKS
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Разные пары «оттенок + техника»: сначала по технике на каждый оттенок, потом вторые.
    Повторная техника идёт последней, чтобы образы не были похожи друг на друга."""
    if not shades:
        return []
    out = list(zip(shades, techniques.pick(shades), strict=True))[:n]
    used = {(s["id"], t["id"]) for s, t in out}
    for _ in range(4):
        for s in shades:
            if len(out) >= n:
                return out
            taken = {t["id"] for _, t in out}
            fits = [
                t
                for t in _prefs(s)
                if (s["id"], t) not in used and techniques._fits(techniques.BY_ID[t], s)
            ]
            fresh = [t for t in fits if t not in taken]
            options = fresh or fits
            if not options:
                continue
            pick = options[0]
            out.append((s, techniques.BY_ID[pick]))
            used.add((s["id"], pick))
    return out


def mix_men_cuts(
    picked: list[dict[str, Any]], catalog: list[dict[str, Any]], shape_id: str
) -> list[dict[str, Any]]:
    """До восьми мужских стрижек под форму лица: рекомендованные плюс средние и длинные."""
    fitting = [
        c
        for c in catalog
        if shape_id in (c.get("fits_face_shapes") or [])
        and shape_id not in (c.get("avoid_face_shapes") or [])
    ]
    buckets: dict[str, list[dict[str, Any]]] = {"short": [], "medium": [], "long": []}
    seen: set[str] = set()

    def push(cut: dict[str, Any]) -> None:
        cid = str(cut.get("id", ""))
        if not cid or cid in seen:
            return
        seen.add(cid)
        length = str(cut.get("length") or "short")
        buckets.setdefault(length, []).append(cut)

    for cut in picked:
        push(cut)
    rank = {cid: i for i, cid in enumerate(_MEDIUM_FIRST)}
    fitting = sorted(fitting, key=lambda c: rank.get(str(c.get("id")), len(rank)))
    for cut in fitting:
        push(cut)
    chosen: list[dict[str, Any]] = []
    for length, quota in _LENGTH_QUOTA.items():
        chosen.extend(buckets.get(length, [])[:quota])
    if len(chosen) < LOOKS:
        for cut in fitting + picked:
            if cut not in chosen:
                chosen.append(cut)
            if len(chosen) >= LOOKS:
                break
    groups = {
        length: [c for c in chosen if str(c.get("length") or "short") == length]
        for length in ("short", "medium", "long")
    }
    index = {length: 0 for length in groups}
    out: list[dict[str, Any]] = []
    for length in _LENGTH_ORDER:
        group = groups[length]
        if index[length] < len(group):
            out.append(group[index[length]])
            index[length] += 1
    for cut in chosen:
        if cut not in out:
            out.append(cut)
    return out[:LOOKS] or picked


# Женские образы: сколько стрижек каждой длины при нынешней длине волос. Длиннее нынешней
# не предлагаем, а внутри этого раскладываем от короткой до нынешней, чтобы образы были
# разные по стрижке, а не одна стрижка в двух цветах.
_WOMEN_QUOTA = {
    "long": {"short": 2, "medium": 3, "long": 3},
    "medium": {"short": 3, "medium": 5},
    "short": {"short": 8},
}
_RANK = {"short": 0, "medium": 1, "long": 2}
# Из коротких сначала каре: тем, кто носит длину, пикси в первом же добранном образе слишком резко.
_SHORT_FIRST = (
    "italian_bob",
    "bob_chin_blunt",
    "bob_graduated",
    "bob_french",
    "bob_asym",
    "curly_short",
    "short_shag",
    "crop_textured",
    "pixie_long_top",
    "pixie_classic",
)


def mix_women_cuts(
    picked: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
    shape_id: str,
    now: str | None,
    avoid: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Восемь разных женских стрижек: выбранные моделью плюс добор из каталога под форму лица.

    Не длиннее волос сейчас (без hair_length_now не длиннее самой длинной стрижки модели).
    Порядок по кругу от нынешней длины к короткой, внутри длины сначала стрижки модели.
    """
    if now not in _RANK:
        ranks = [_RANK[str(c.get("length"))] for c in picked if c.get("length") in _RANK]
        now = ("short", "medium", "long")[max(ranks, default=2)]
    quota = _WOMEN_QUOTA[str(now)]
    limit = _RANK[str(now)]
    avoid = avoid or set()
    buckets: dict[str, list[dict[str, Any]]] = {length: [] for length in quota}
    seen: set[str] = set()

    def fits(cut: dict[str, Any]) -> bool:
        return (
            shape_id in (cut.get("fits_face_shapes") or [])
            and shape_id not in (cut.get("avoid_face_shapes") or [])
            and str(cut.get("id")) not in avoid
        )

    def push(cut: dict[str, Any]) -> None:
        cid, length = str(cut.get("id", "")), str(cut.get("length"))
        if cid and cid not in seen and length in buckets and _RANK[length] <= limit:
            seen.add(cid)
            buckets[length].append(cut)

    for cut in picked:
        push(cut)
    rank = {cid: i for i, cid in enumerate(_SHORT_FIRST)}
    for cut in sorted(catalog, key=lambda c: rank.get(str(c.get("id")), -1)):
        if fits(cut):
            push(cut)
    # Квота по длинам; если какой-то длины в каталоге не хватает, добираем соседними.
    take = {length: min(n, len(buckets[length])) for length, n in quota.items()}
    spare = LOOKS - sum(take.values())
    for length in sorted(quota, key=lambda x: -_RANK[x]):
        extra = min(spare, len(buckets[length]) - take[length])
        take[length] += extra
        spare -= extra
    groups = {length: buckets[length][: take[length]] for length in quota}
    order = sorted(quota, key=lambda x: -_RANK[x])
    out: list[dict[str, Any]] = []
    while len(out) < sum(take.values()):
        for length in order:
            if groups[length]:
                out.append(groups[length].pop(0))
    return out or picked


def looks(
    shades: list[dict[str, Any]],
    cuts: list[dict[str, Any]],
    colors: list[dict[str, Any]],
    male: bool = False,
) -> list[dict[str, Any]]:
    """Образы для отчёта: стрижки по кругу, к каждому оттенку своя техника и нейтральная одежда."""
    out = []
    wardrobe = MEN_OUTFITS if male else OUTFITS
    for i, (s, t) in enumerate(combos(shades)):
        cut = cuts[i % len(cuts)]
        style = wardrobe[i % len(wardrobe)]
        color = colors[i % len(colors)]
        look: dict[str, Any] = {
            "key": f"studio_{i + 1}",
            "cut": {
                "id": cut["id"],
                "name": cut["name_ru"],
                "length": cut["length"],
                "description": cut["description"],
                "why": cut.get("why", ""),
            },
            "shade": {
                "id": s["id"],
                "name": s["name_ru"],
                "hex": s["hex"],
                "level": int(s["level"]),
                "note": s.get("note", ""),
            },
            "technique": {"id": t["id"], "name": t["name_ru"], "note": t["note"]},
            "outfit": {"style": style, "hex": color["hex"], "name": color.get("name_ru", "")},
            "gender": "male" if male else "female",
        }
        out.append(look)
    return out


def _words(slug: str) -> str:
    return slug.removeprefix("m_").replace("_", " ")


# Одно слово «medium» нейронка понимала вольно и дорисовывала волосы ниже плеч.
LENGTH_WORDS = {
    "short": "Short hair: the ends stay above the chin, no hair reaches the shoulders.",
    "medium": "Medium length: the ends stop between the chin and the shoulders, no hair "
    "below the shoulders, do not make it long.",
    "long": "Long hair: the ends fall below the shoulders.",
}


def length_words(length: str) -> str:
    return LENGTH_WORDS.get(length, f"{length} length.")


def prompt(look: dict[str, Any]) -> str:
    cut, shade, tech, outfit = look["cut"], look["shade"], look["technique"], look["outfit"]
    hair = (
        f"Hairstyle: {_words(cut['id'])}. {length_words(cut['length'])} "
        f"{draw_words(cut)} Base hair colour at the root: {_words(shade['id'])} "
        f"({shade['hex']}). Colouring: {STRONG.get(tech['id'], tech['id'])}. "
    )
    if look.get("gender") == "male":
        return (
            "Create a professional studio portrait of the same man from the photo. "
            "Keep his identity exactly: same face shape, facial features, eyes, nose, lips, skin "
            "tone, age and natural skin texture. No beautifying, no face slimming, no plastic "
            "skin. "
            "Clean natural skin, no makeup. Do not add a beard; keep only the facial hair already "
            "visible in the photo. Relaxed confident expression, slight closed-mouth smile. "
            + hair
            + "Make the haircut clearly different from the photo when the described length is "
            "medium or long: show that length and shape, not a buzz cut. Salon finish: healthy "
            "hair, natural texture, no wig look, no frizz. "
            f"Outfit: {outfit['style']}, colour {colour_words(outfit['hex'])}, "
            "plain men's clothing, no logos, "
            "no patterns. No earrings, no necklace. Keep his body shape and proportions. "
            "Replace the room: light warm grey seamless studio background, no wallpaper, no sofa, "
            "warm soft diffused light, chest-up framing, facing the camera. "
            "Photorealistic, real photo shoot, not AI art."
        )
    return (
        "Create a professional studio beauty portrait of the same woman from the photo. "
        "Keep her identity exactly: same face shape, facial features, eyes, nose, lips, skin "
        "tone, age and natural skin texture. No beautifying, no face slimming, no plastic skin. "
        "Fresh light daytime makeup: even luminous skin with natural glow, softly groomed brows, "
        "clean mascara, a hint of soft peach-rose blush, nude rosy lip tint. No eyeliner, no "
        "false lashes, no heavy contour, no evening makeup. Relaxed confident expression, soft "
        f"slight smile. Hairstyle: {_words(cut['id'])}. {length_words(cut['length'])} "
        f"{draw_words(cut)} {RESTYLE} Base hair colour at the root: {_words(shade['id'])} "
        f"({shade['hex']}). Colouring: {STRONG.get(tech['id'], tech['id'])}. Trendy salon "
        "colour, eye-catching, expensive looking. Salon finish: glossy healthy hair styled "
        f"exactly as described, no frizz. Outfit: {outfit['style']}, solid colour "
        f"{colour_words(outfit['hex'])}, "
        "minimal elegant style, no logos, no patterns. Tiny gold stud earrings only, no "
        "necklace. Keep her body shape and proportions. Setting: light warm grey seamless studio "
        "background, warm soft diffused light, chest-up framing, facing the camera. "
        "Photorealistic, real photo shoot, not AI art."
    )


def too_light(look: dict[str, Any], native: int | None) -> bool:
    """Нужно ли предупредить, что за один визит так не посветлеть."""
    if native is None:
        return False
    d = int(look["shade"]["level"]) - int(native)
    return d >= 3 or (look["technique"]["id"] not in DARKEN and d >= 2)
