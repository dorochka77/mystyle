"""Перегенерация даёт новый образ: другую стрижку не длиннее волос сейчас и другой оттенок."""

from typing import Any

from app.infrastructure.razbor import engine_adapter, studio

CUTS = {c["id"]: c for c in engine_adapter._catalog("haircuts.json")}


def _look(key: str, cut: str, shade: str) -> dict[str, Any]:
    c = CUTS[cut]
    return {
        "key": key,
        "cut": {
            "id": cut,
            "name": c["name_ru"],
            "length": c["length"],
            "description": "",
            "why": "",
        },
        "shade": {"id": shade, "name": shade, "hex": "#B79A7A", "level": 8, "note": ""},
        "technique": {"id": "babylights", "name": "Бэбилайтс", "note": ""},
        "outfit": {"style": "blouse", "hex": "#F4EFE6", "name": "Молочный"},
        "gender": "female",
    }


def _report(**extra: Any) -> dict[str, Any]:
    looks = [
        _look("studio_1", "lob_wavy", "pearl_blonde"),
        _look("studio_2", "layered_medium", "honey_blonde"),
        _look("studio_3", "curtain_medium", "pearl_blonde"),
        _look("studio_4", "lob_straight", "honey_blonde"),
    ]
    return {
        "face_shape": {"id": "oval"},
        "color_type": {"id": "light_spring"},
        "hair_level": 8,
        "haircuts_avoid": [],
        "looks": looks,
        **extra,
    }


def test_new_look_changes_cut_and_shade_and_keeps_the_rest() -> None:
    report = _report()
    old = report["looks"][0]
    new = engine_adapter.new_look(report, "studio_1")
    assert new is not None
    assert new["key"] == "studio_1"
    assert new["cut"]["id"] not in {lk["cut"]["id"] for lk in report["looks"]}
    assert new["shade"]["id"] != old["shade"]["id"]
    assert new["outfit"] == old["outfit"]


def test_old_report_never_gets_a_cut_longer_than_its_cuts() -> None:
    report = _report()
    for _ in range(6):
        new = engine_adapter.new_look(report, "studio_1")
        assert new is not None
        assert new["cut"]["length"] in ("short", "medium")
        report["looks"][0] = new


def test_hair_length_now_limits_the_new_cut() -> None:
    report = _report(hair_length_now="short")
    new = engine_adapter.new_look(report, "studio_2")
    assert new is not None
    assert new["cut"]["length"] == "short"


def test_avoided_cuts_are_skipped() -> None:
    report = _report()
    first = engine_adapter.new_look(report, "studio_1")
    assert first is not None
    report["haircuts_avoid"] = [{"id": first["cut"]["id"]}]
    again = engine_adapter.new_look(report, "studio_1")
    assert again is not None
    assert again["cut"]["id"] != first["cut"]["id"]


def test_unknown_look_gives_nothing() -> None:
    assert engine_adapter.new_look(_report(), "studio_9") is None


def test_prompt_spells_out_where_medium_hair_ends() -> None:
    p = studio.prompt(_report()["looks"][0])
    assert "no hair below the shoulders" in p
    assert "medium length." not in p


def test_repeated_regeneration_does_not_return_earlier_variants() -> None:
    report = _report()
    shown = [(report["looks"][0]["cut"]["id"], report["looks"][0]["shade"]["id"])]
    for _ in range(3):
        new = engine_adapter.new_look(report, "studio_1")
        assert new is not None
        assert new["cut"]["id"] not in {c for c, _ in shown}
        assert new["shade"]["id"] not in {s for _, s in shown}
        shown.append((new["cut"]["id"], new["shade"]["id"]))
        report["looks"][0] = new
