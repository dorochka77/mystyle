"""Каждая стрижка рисуется по своему описанию, а не по названию."""

import json
from pathlib import Path

from app.infrastructure.razbor import studio
from app.infrastructure.razbor.cut_draw import DRAW, RESTYLE

CATALOG = Path(studio.__file__).parent / "assets" / "catalog" / "haircuts.json"


def _look(cut_id: str, length: str) -> dict[str, object]:
    return {
        "cut": {"id": cut_id, "length": length, "description": "русский текст"},
        "shade": {"id": "warm_brown", "hex": "#6b4a3a"},
        "technique": {"id": "soft_balayage"},
        "outfit": {"style": "silk blouse", "hex": "#f0e6d8"},
        "gender": "female",
    }


def test_every_catalog_cut_has_a_drawing_description() -> None:
    ids = {c["id"] for c in json.loads(CATALOG.read_text())}
    assert ids == set(DRAW)


def test_female_prompt_draws_the_cut_and_drops_the_old_hairstyle() -> None:
    text = studio.prompt(_look("bob_french", "short"))
    assert DRAW["bob_french"] in text
    assert RESTYLE in text
    assert "русский текст" not in text
    assert "voluminous blow-dry" not in text


def test_unknown_cut_keeps_report_description() -> None:
    assert "русский текст" in studio.prompt(_look("new_cut", "medium"))


def test_cut_silhouettes_differ() -> None:
    assert len(set(DRAW.values())) == len(DRAW)
