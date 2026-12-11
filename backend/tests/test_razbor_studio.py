import json
from pathlib import Path

import pytest

from app.infrastructure.razbor import studio

NAVY = [{"name_ru": "Синий", "hex": "#1F2E4A"}, {"name_ru": "Персиковый", "hex": "#FFCBA4"}]

CAT = Path(__file__).parents[1] / "app/infrastructure/razbor/assets/catalog"
COLORS = {c["id"]: c for c in json.loads((CAT / "hair-colors.json").read_text(encoding="utf-8"))}
CUTS = json.loads((CAT / "haircuts.json").read_text(encoding="utf-8"))[:4]


@pytest.mark.parametrize("n_shades", [1, 3, 5, 8])
def test_образы_не_повторяются(n_shades: int) -> None:
    shades = list(COLORS.values())[:n_shades]
    looks = studio.looks(shades, CUTS, NAVY)
    pairs = [(lk["shade"]["id"], lk["technique"]["id"]) for lk in looks]
    assert len(pairs) == len(set(pairs))
    assert len(looks) == min(8, len(looks))
    assert len(looks) >= min(8, n_shades)


def test_из_пяти_оттенков_восемь_образов_и_разные_техники() -> None:
    ids = ["ash_blonde", "beige_blonde", "light_brown_ash", "mushroom_brown", "ash_brown"]
    looks = studio.looks([COLORS[i] for i in ids], CUTS, NAVY)
    assert len(looks) == 8
    assert len({lk["technique"]["id"] for lk in looks}) >= 5
    assert {lk["outfit"]["hex"] for lk in looks} == {"#1F2E4A", "#FFCBA4"}


def test_предупреждение_о_сильном_осветлении() -> None:
    lk = {"shade": {"level": 6}, "technique": {"id": "airtouch"}}
    assert studio.too_light(lk, 3)
    assert studio.too_light(lk, 4)
    assert not studio.too_light(lk, 5)
    deep = {"shade": {"level": 5}, "technique": {"id": "color_drenching"}}
    assert not studio.too_light(deep, 3)
    assert not studio.too_light(lk, None)


def test_одежда_только_из_палитры_цветотипа_и_без_цветов_которые_не_идут() -> None:
    import json
    from pathlib import Path

    from app.infrastructure.razbor.engine_adapter import ASSETS, outfit_colors

    types = json.loads((Path(ASSETS) / "color-types.json").read_text(encoding="utf-8"))
    for ctype in types:
        colors = outfit_colors(ctype)
        palette = {p["hex"] for p in ctype["palette"]}
        avoid = {p["hex"].upper() for p in ctype["avoid"]}
        assert len(colors) == 8, ctype["id"]
        assert {c["hex"] for c in colors} <= palette, ctype["id"]
        assert not {c["hex"].upper() for c in colors} & avoid, ctype["id"]
        assert len({c["hex"] for c in colors}) == 8, ctype["id"]


def test_цвет_одежды_в_запросе_словами() -> None:
    ids = ["ash_blonde", "beige_blonde", "light_brown_ash"]
    look = studio.looks(
        [COLORS[i] for i in ids], CUTS, [{"name_ru": "Персиковый", "hex": "#FFCBA4"}]
    )[0]
    assert "peach (#FFCBA4)" in studio.prompt(look)
    assert look["outfit"]["name"] == "Персиковый"
