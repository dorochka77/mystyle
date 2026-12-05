import json
from pathlib import Path

import pytest

from app.infrastructure.razbor import studio

CAT = Path(__file__).parents[1] / "app/infrastructure/razbor/assets/catalog"
COLORS = {c["id"]: c for c in json.loads((CAT / "hair-colors.json").read_text(encoding="utf-8"))}
CUTS = json.loads((CAT / "haircuts.json").read_text(encoding="utf-8"))[:4]


@pytest.mark.parametrize("n_shades", [1, 3, 5, 8])
def test_образы_не_повторяются(n_shades: int) -> None:
    shades = list(COLORS.values())[:n_shades]
    looks = studio.looks(shades, CUTS, "#1F2E4A")
    pairs = [(lk["shade"]["id"], lk["technique"]["id"]) for lk in looks]
    assert len(pairs) == len(set(pairs))
    assert len(looks) == min(8, len(looks))
    assert len(looks) >= min(8, n_shades)


def test_из_пяти_оттенков_восемь_образов_и_разные_техники() -> None:
    ids = ["ash_blonde", "beige_blonde", "light_brown_ash", "mushroom_brown", "ash_brown"]
    looks = studio.looks([COLORS[i] for i in ids], CUTS, "#1F2E4A")
    assert len(looks) == 8
    assert len({lk["technique"]["id"] for lk in looks}) >= 5
    assert {lk["outfit"]["hex"] for lk in looks} >= {"#1F2E4A"}


def test_предупреждение_о_сильном_осветлении() -> None:
    lk = {"shade": {"level": 6}, "technique": {"id": "airtouch"}}
    assert studio.too_light(lk, 3)
    assert studio.too_light(lk, 4)
    assert not studio.too_light(lk, 5)
    deep = {"shade": {"level": 5}, "technique": {"id": "color_drenching"}}
    assert not studio.too_light(deep, 3)
    assert not studio.too_light(lk, None)
