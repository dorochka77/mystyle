import json

import pytest

from app.infrastructure.razbor.engine import pipeline as p

LEVEL = {c["id"]: c["level"] for c in p.HCOL}


def test_no_grey_or_neon_in_catalog() -> None:
    ids = set(LEVEL)
    assert "silver_graphite" not in ids
    assert {"teak_brunette", "maple_brunette", "dark_cherry_brown"} <= ids
    for t in p.CT.values():
        assert set(t["hair_shade_ids"]) <= ids


@pytest.mark.parametrize("ctype", list(p.CT))
@pytest.mark.parametrize("level", range(1, 11))
def test_shade_list_stays_near_natural_level(ctype: str, level: int) -> None:
    pool = p.shade_list(ctype, level)
    assert len(pool) >= 3
    near = [c for c in pool if abs(c["level"] - level) <= p.MAX_LEVEL_STEP]
    if len(near) >= 3:
        assert pool == near


def test_dark_hair_never_gets_platinum() -> None:
    a = {"hair_colors": [{"id": "platinum"}, {"id": "espresso"}, {"id": "dark_chocolate"}]}
    out = p.fit_level(a, "bright_winter", 2)
    ids = [c["id"] for c in out["hair_colors"]]
    assert "platinum" not in ids
    assert len(set(ids)) == 3
    assert all(abs(LEVEL[i] - 2) <= 3 for i in ids)


def test_diversify_replaces_with_closest_to_natural() -> None:
    a = {"hair_colors": [{"id": "espresso"}, {"id": "soft_black_brown"}, {"id": "dark_chocolate"}]}
    out = p.diversify(json.loads(json.dumps(a)), "deep_autumn", 3)
    ids = [c["id"] for c in out["hair_colors"]]
    assert all(abs(LEVEL[i] - 3) <= 3 for i in ids)


def test_prompt_lists_only_allowed_shades() -> None:
    prompt = p.build_prompt("female", None, ["bright_winter"], 2)
    assert "platinum |" not in prompt
    assert "espresso |" in prompt
    assert "не учитывай" not in prompt


def test_pools_cover_mid_levels() -> None:
    """У каждого цветотипа минимум 6 оттенков, у зим есть средние уровни."""
    from app.infrastructure.razbor.engine import pipeline as p

    for t in p.CT:
        assert len(p.shade_list(t)) >= 6, t
    for t in ("deep_winter", "cool_winter", "bright_winter"):
        near = [c for c in p.shade_list(t, 6) if abs(c["level"] - 6) <= 3]
        assert len(near) >= 3, t
