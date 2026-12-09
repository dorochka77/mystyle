"""Классификатор цветотипа по синтетическим замерам Lab, без фото."""

import math

from app.infrastructure.razbor.engine import pipeline as p

AUTUMN = {"soft_autumn", "warm_autumn", "deep_autumn"}
SUMMER = {"soft_summer", "cool_summer", "light_summer"}
WINTER = {"bright_winter", "cool_winter", "deep_winter"}
SPRING = {"bright_spring", "warm_spring", "light_spring"}
BRIGHT = {"bright_winter", "bright_spring"}


def swatch(L: float, a: float, b: float) -> dict:
    return {
        "L": float(L),
        "a": float(a),
        "b": float(b),
        "hue": round(math.degrees(math.atan2(b, a)), 1),
        "chroma": round(math.hypot(a, b), 1),
    }


def classify(skin: tuple, hair: tuple, eye: tuple, cast: float = 0.0) -> dict:
    return p.classify(
        {"skin": swatch(*skin), "hair": swatch(*hair), "eye": swatch(*eye)},
        cast,
    )


def test_приглушённая_олива_с_тёмными_волосами_не_яркая_зима() -> None:
    """Высокий контраст и слегка холодный свет раньше утягивали в яркую зиму."""
    c = classify((72, 7, 9), (12, 4, 4), (30, 5, 7))
    assert c["id"] not in BRIGHT
    assert c["id"] in AUTUMN
    assert c["debug"]["chroma_term"] < p.MUTED_CHROMA


def test_тёплая_олива_с_высоким_контрастом_остаётся_осенью() -> None:
    c = classify((68, 6, 16), (16, 6, 8), (28, 4, 10))
    assert c["id"] in AUTUMN
    assert c["id"] not in BRIGHT


def test_оливковый_подтон_при_лёгком_холоде_света_это_осень() -> None:
    c = classify((64, 7, 10), (14, 5, 6), (26, 5, 8))
    assert c["id"] in AUTUMN
    assert c["id"] not in BRIGHT


def test_настоящая_яркая_зима_с_чистыми_холодными_цветами() -> None:
    c = classify((70, 20, 8), (14, 4, 2), (42, 16, 6))
    assert c["id"] == "bright_winter"
    assert c["debug"]["chroma_term"] >= p.MUTED_CHROMA


def test_настоящая_яркая_весна() -> None:
    c = classify((68, 14, 28), (32, 16, 22), (42, 12, 20))
    assert c["id"] == "bright_spring"


def test_мягкая_осень() -> None:
    c = classify((58, 8, 18), (28, 8, 12), (35, 6, 12))
    assert c["id"] == "soft_autumn"


def test_глубокая_осень() -> None:
    c = classify((42, 10, 22), (14, 10, 16), (24, 8, 16))
    assert c["id"] == "deep_autumn"


def test_мягкое_лето() -> None:
    c = classify((58, 12, 8), (36, 6, 4), (40, 6, 5))
    assert c["id"] == "soft_summer"


def test_светлое_лето() -> None:
    c = classify((74, 16, 8), (55, 8, 4), (55, 8, 5))
    assert c["id"] == "light_summer"


def test_светлая_весна() -> None:
    c = classify((75, 12, 22), (55, 12, 18), (50, 8, 14))
    assert c["id"] == "light_spring"


def test_глубокая_зима() -> None:
    c = classify((45, 16, 8), (12, 4, 2), (22, 8, 4))
    assert c["id"] == "deep_winter"


def test_розовый_холодный_подтон_не_путать_с_оливой() -> None:
    c = classify((70, 18, 6), (16, 4, 2), (40, 10, 4))
    assert c["id"] in WINTER
    assert c["id"] not in AUTUMN


def test_приглушённая_хрома_не_даёт_яркий_тип() -> None:
    c = classify((68, 8, 8), (16, 5, 5), (28, 5, 6))
    assert c["debug"]["chroma_term"] < p.MUTED_CHROMA
    assert c["id"] not in BRIGHT


def test_умеренный_цветной_свет_ослабляет_подтон() -> None:
    light = p.light_check("unused", {"gains": [1.35, 1.0, 1.0], "sclera_rgb": [180, 180, 200]})
    assert light["cast"] > 0
    warm = classify((72, 7, 9), (12, 4, 4), (30, 5, 7), cast=0)
    faded = classify((72, 7, 9), (12, 4, 4), (30, 5, 7), cast=light["cast"])
    assert abs(faded["axes"]["warm"]) <= abs(warm["axes"]["warm"]) + 1e-9


def test_предупреждение_по_старой_шкале_а_цветотип_по_новой() -> None:
    moderate = p.light_check("unused", {"gains": [1.46, 1.0, 1.0], "sclera_rgb": [180, 180, 180]})
    assert moderate["cast"] > 12
    assert moderate["cast_warn"] <= 12
    strong = p.light_check("unused", {"gains": [1.62, 1.0, 1.0], "sclera_rgb": [180, 180, 180]})
    assert strong["cast_warn"] > 12
