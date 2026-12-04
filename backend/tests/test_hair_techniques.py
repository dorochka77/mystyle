"""Модная техника к оттенкам: разная у трёх образов и подходит по светлоте."""

import pytest

from app.infrastructure.razbor import techniques
from app.infrastructure.razbor.engine import pipeline as p


@pytest.mark.parametrize("ctype", list(p.CT))
@pytest.mark.parametrize("level", range(1, 11))
def test_three_distinct_fitting_techniques(ctype: str, level: int) -> None:
    shades = p.shade_list(ctype, level)[:3]
    picked = techniques.pick(shades)
    assert len({t["id"] for t in picked}) == len(shades)
    for shade, tech in zip(shades, picked, strict=True):
        assert tech["min_level"] <= shade["level"] <= tech["max_level"]


def test_no_neon_in_techniques() -> None:
    text = " ".join(t["prompt"] + t["name_ru"] for t in techniques.TECH).lower()
    for bad in ("neon", "turquoise", "pastel", "grey", "silver"):
        assert bad not in text


def test_banal_styles_removed_cascade_kept() -> None:
    ids = {c["id"] for c in p.HC}
    assert {"cascade", "long_waves", "layered_medium", "italian_bob"} <= ids
    assert not ids & {
        "high_pony",
        "sleek_back",
        "messy_bun_top",
        "low_ponytail_side",
        "wolf_cut",
        "bixie",
    }
