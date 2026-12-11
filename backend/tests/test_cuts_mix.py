"""Восемь женских образов с разными стрижками, разложенными от короткой до нынешней длины."""

from collections import Counter

from app.infrastructure.razbor import engine_adapter, studio

CAT = engine_adapter._catalog("haircuts.json")
BY = {c["id"]: c for c in CAT}


def _mix(shape: str, now: str | None, picked: list[str], avoid: set[str] | None = None):
    return studio.mix_women_cuts([BY[i] for i in picked], CAT, shape, now, avoid)


def test_long_hair_gets_eight_different_cuts_from_bob_to_long() -> None:
    picked = ["long_layers", "long_waves", "cascade", "face_framing_long"]
    out = _mix("oval", "long", picked)
    ids = [c["id"] for c in out]
    assert len(ids) == 8 == len(set(ids))
    assert Counter(c["length"] for c in out) == {"short": 2, "medium": 3, "long": 3}
    assert ids[0] == "long_layers"
    assert not any(i.startswith("pixie") for i in ids)


def test_medium_hair_never_gets_long_cuts() -> None:
    out = _mix("oval", "medium", ["lob_straight", "lob_wavy", "bob_french", "layered_medium"])
    assert len({c["id"] for c in out}) == 8
    assert {c["length"] for c in out} <= {"short", "medium"}


def test_short_hair_gets_only_short_cuts() -> None:
    out = _mix("oval", "short", ["bob_french", "pixie_classic"])
    assert out
    assert {c["length"] for c in out} == {"short"}


def test_cuts_fit_the_face_and_skip_avoided() -> None:
    out = _mix("round", "long", ["long_layers"], avoid={"lob_straight"})
    for c in out:
        assert "round" in c["fits_face_shapes"]
    assert "lob_straight" not in {c["id"] for c in out}


def test_without_length_now_nothing_longer_than_model_cuts() -> None:
    out = _mix("oval", None, ["lob_straight", "bob_french"])
    assert {c["length"] for c in out} <= {"short", "medium"}
