"""Генератор схемы лица для блоков «макияж» и «уход»: один JSON для сайта и PDF.

Запуск: python3 docs/razbor/face-sketch/gen.py
Пишет backend/app/infrastructure/razbor/assets/catalog/face-sketch.json и
frontend/src/features/order/face-sketch.json (файлы одинаковые, это проверяет тест).

Лицо одно на все формы: мягкий овал с округлым подбородком (решение Jaja 12.12: контуры
под каждую форму выглядели неестественно). От формы лица зависят только зоны: тень
скульптора, свет, направление румян и форма бровей.
"""

import json
from pathlib import Path

CX = 60.0

# Мягкий овал: широкий округлый лоб, плавные скулы, округлый подбородок.
OUTLINE = (
    "M60 18 C79 18 95 28 98 48 C100 63 99 79 95 93 "
    "C90 110 77 128 60 130 C43 128 30 110 25 93 "
    "C21 79 20 63 22 48 C25 28 41 18 60 18 Z"
)
HAIR = (
    "M25 52 C25 26 40 13 60 13 C80 13 95 26 95 52 "
    "C90 38 80 31 60 31 C40 31 30 38 25 52 Z"
)

EYES = [dict(cx=45.5, cy=66, rx=7.2, ry=2.9), dict(cx=74.5, cy=66, rx=7.2, ry=2.9)]
NOSE = "M57.5 80 Q60 84 62.5 80"
LIPS = "M51.5 101 Q55.5 97.6 60 100.2 Q64.5 97.6 68.5 101 Q60 106.4 51.5 101 Z"

# Брови: мягкая дуга, излом, плавная дуга, прямая.
BROWS = {
    "soft": ("M35.5 57.5 Q45.5 51.8 55.5 56.3", "M64.5 56.3 Q74.5 51.8 84.5 57.5"),
    "angled": ("M35.5 58 Q44 55.8 47.5 52.2 Q51.5 54.8 55.5 56.8", "M64.5 56.8 Q68.5 54.8 72.5 52.2 Q76 55.8 84.5 58"),
    "arch": ("M35.5 58.2 Q45 50.6 55.5 56.6", "M64.5 56.6 Q75 50.6 84.5 58.2"),
    "straight": ("M35.5 56 Q45.5 54.2 55.5 56", "M64.5 56 Q74.5 54.2 84.5 56"),
}

# Румяна: (cx от центра по x влево, cy, rx, ry, наклон). Правое зеркально.
BLUSH = {
    "round_apple": (19.5, 86, 7.5, 5.2, 0),
    "diag_up": (19.5, 83.5, 9.5, 3.6, -28),
    "circle": (19.5, 87, 6.6, 6.0, 0),
    "low_in": (16.5, 90, 8.0, 4.6, 12),
    "under_horiz": (19.0, 91, 9.5, 3.4, 0),
    "horiz": (20.5, 86.5, 11.0, 3.3, 0),
}


def ell(cx, cy, rx, ry, rot=0):
    return dict(cx=round(cx, 1), cy=round(cy, 1), rx=rx, ry=ry, rot=rot)


def pair(spec):
    dx, cy, rx, ry, rot = spec
    return [ell(CX - dx, cy, rx, ry, -rot), ell(CX + dx, cy, rx, ry, rot)]


# Зоны тени: вытянутые мягкие пятна (cx, cy, rx, ry, наклон), пара слева/справа или одно по центру.
def shadeside(cx, cy, rx, ry, rot):
    return [ell(cx, cy, rx, ry, -rot), ell(120 - cx, cy, rx, ry, rot)]


SHAPES = {
    # овал: лёгкая тень под скулой
    "oval": dict(brow="soft", blush="round_apple", shade=shadeside(38.5, 92, 8.5, 2.4, -22), light=[]),
    # круг: тень под скулой и по бокам лба, румяна диагональю вверх
    "round": dict(
        brow="angled",
        blush="diag_up",
        shade=shadeside(39, 92.5, 8.5, 2.6, -22) + shadeside(37, 45, 4.2, 8.5, -18),
        light=[],
    ),
    # квадрат: тень на углы челюсти и уголки лба
    "square": dict(
        brow="arch",
        blush="circle",
        shade=shadeside(35.5, 111, 5.0, 6.5, -30) + shadeside(36, 44, 4.2, 7.5, -18),
        light=[],
    ),
    # сердце: тень по бокам лба, свет на подбородок
    "heart": dict(
        brow="soft",
        blush="low_in",
        shade=shadeside(36.5, 45, 4.2, 8.5, -18),
        light=[ell(60, 120, 7.0, 4.0)],
    ),
    # ромб: тень на самую широкую часть скул, свет на лоб и подбородок
    "diamond": dict(
        brow="straight",
        blush="under_horiz",
        shade=shadeside(34.5, 80, 4.0, 8.5, -8),
        light=[ell(60, 39, 10.0, 4.5), ell(60, 120, 6.5, 3.8)],
    ),
    # вытянутое: тень у линии роста волос и под подбородком, румяна горизонтально
    "oblong": dict(
        brow="straight",
        blush="horiz",
        shade=[ell(60, 37, 17, 3.4), ell(60, 124, 9.5, 2.8)],
        light=[],
    ),
}

# Номера: 1 брови, 2 румяна, 3 скулы, 4 губы (справа от губ, подбородок свободен для света).
BADGES = [[60, 45.5], [13.5, 86], [106.5, 84], [77.5, 101.5]]
# Уход (мужской): 1 линия роста, 2 щёки, 3 зона бритья, 4 челюсть.
CARE_BADGES = [[60, 45.5], [13.5, 86], [106.5, 84], [68.5, 117.5]]


def main():
    shapes = {}
    for name, s in SHAPES.items():
        shapes[name] = dict(
            brows=list(BROWS[s["brow"]]),
            blush=pair(BLUSH[s["blush"]]),
            shade=s["shade"],
            light=s["light"],
        )
    out = {
        "viewBox": "0 0 120 150",
        "face": dict(outline=OUTLINE, hair=HAIR, eyes=EYES, nose=NOSE, lips=LIPS, badges=BADGES, care_badges=CARE_BADGES),
        "shapes": shapes,
    }
    txt = json.dumps(out, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    root = Path(__file__).resolve().parents[3]
    for p in (
        root / "backend/app/infrastructure/razbor/assets/catalog/face-sketch.json",
        root / "frontend/src/features/order/face-sketch.json",
    ):
        p.write_text(txt + "\n", encoding="utf-8")
    print(len(txt), "bytes")


if __name__ == "__main__":
    main()
