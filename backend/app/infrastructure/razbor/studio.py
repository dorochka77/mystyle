"""Восемь студийных образов: стрижка, оттенок с модной техникой и лёгкий дневной макияж.

Подбор кодом по каталогам, без нейросети. Нейросеть только рисует картинку по готовому запросу.
"""

from typing import Any

from app.infrastructure.razbor import techniques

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

# Одежда нейтральная, как в студийных разборах: волосы главные, вещи их не перебивают.
OUTFITS: list[tuple[str, str]] = [
    ("a soft knit sweater slipping off one shoulder", "#F1EADF"),
    ("a tailored blazer over a silk camisole with a soft V neckline", "#CDB89B"),
    ("a fitted top with a V neckline", "navy"),
    ("an elegant one-shoulder top", "#151515"),
    ("a wrap top with a V neckline", "#5A3E2E"),
    ("an oversized blazer over a fine top", "#4A4A4C"),
    ("a silk blouse with an open collar", "#F4EFE6"),
    ("a structured blazer with a V neckline", "navy"),
]

DARKEN = {"color_drenching", "tone_on_tone", "tortoiseshell"}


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


def looks(
    shades: list[dict[str, Any]], cuts: list[dict[str, Any]], navy: str
) -> list[dict[str, Any]]:
    """Образы для отчёта: стрижки по кругу, к каждому оттенку своя техника и нейтральная одежда."""
    out = []
    for i, (s, t) in enumerate(combos(shades)):
        cut = cuts[i % len(cuts)]
        style, color = OUTFITS[i % len(OUTFITS)]
        out.append(
            {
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
                "outfit": {"style": style, "hex": navy if color == "navy" else color},
            }
        )
    return out


def _words(slug: str) -> str:
    return slug.replace("_", " ")


def prompt(look: dict[str, Any]) -> str:
    cut, shade, tech, outfit = look["cut"], look["shade"], look["technique"], look["outfit"]
    return (
        "Create a professional studio beauty portrait of the same woman from the photo. "
        "Keep her identity exactly: same face shape, facial features, eyes, nose, lips, skin "
        "tone, age and natural skin texture. No beautifying, no face slimming, no plastic skin. "
        "Fresh light daytime makeup: even luminous skin with natural glow, softly groomed brows, "
        "clean mascara, a hint of soft peach-rose blush, nude rosy lip tint. No eyeliner, no "
        "false lashes, no heavy contour, no evening makeup. Relaxed confident expression, soft "
        f"slight smile. Hairstyle: {_words(cut['id'])}, {cut['length']} length. "
        f"{cut['description']} Base hair colour at the root: {_words(shade['id'])} "
        f"({shade['hex']}). Colouring: {STRONG.get(tech['id'], tech['id'])}. Trendy salon "
        "colour, eye-catching, expensive looking. Salon finish: glossy healthy hair, smooth "
        f"voluminous blow-dry, no frizz. Outfit: {outfit['style']}, colour {outfit['hex']}, "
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
