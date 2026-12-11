"""Стрижки не длиннее, чем человек носит сейчас: отрезать легко, отращивать годами."""

from app.infrastructure.razbor.engine import pipeline

CUTS = {h["id"]: h for h in pipeline.HC}


def errs(now, ids):
    return pipeline.length_errors(now, [CUTS[i] for i in ids])


def test_short_hair_gets_only_short_cuts():
    assert errs("short", ["pixie_classic", "bob_french", "bob_asym", "italian_bob"]) == []
    assert errs("short", ["pixie_classic", "bob_french", "bob_asym", "long_layers"]) == [
        "haircuts_length"
    ]
    assert errs("short", ["pixie_classic", "bob_french", "bob_asym", "lob_wavy"]) == [
        "haircuts_length"
    ]
    assert errs("short", ["pixie_classic", "bob_french", "bob_asym", "half_up"]) == [
        "haircuts_length"
    ]


def test_few_short_cuts_for_face_means_fewer_cuts_not_longer_ones():
    assert pipeline.cuts_needed("female", "short", pipeline.HC, "round", []) == 3
    assert pipeline.cuts_needed("female", "short", pipeline.HC, "oval", []) == 4
    assert pipeline.cuts_needed("female", "long", pipeline.HC, "round", []) == 4
    assert pipeline.cuts_needed("male", "short", pipeline.HCM, "round", [{"id": "x"}]) == 3


def test_medium_hair_no_long_and_two_medium():
    assert errs("medium", ["bob_french", "pixie_classic", "lob_wavy", "half_up"]) == []
    assert errs("medium", ["bob_french", "lob_wavy", "curtain_medium", "long_layers"]) == [
        "haircuts_length"
    ]
    assert errs("medium", ["bob_french", "pixie_classic", "bob_asym", "lob_wavy"]) == [
        "haircuts_length"
    ]


def test_long_hair_any_cut_but_two_long():
    assert errs("long", ["bob_french", "lob_wavy", "long_layers", "cascade"]) == []
    assert errs("long", ["bob_french", "lob_wavy", "curtain_medium", "long_layers"]) == [
        "haircuts_length"
    ]


def test_unknown_length_is_an_error():
    assert errs(None, ["bob_french", "lob_wavy", "long_layers", "cascade"]) == ["hair_length_now"]


def test_prompt_asks_for_current_length():
    prompt = pipeline.build_prompt("female")
    assert '"hair_length_now"' in prompt
    assert "длиннее, чем сейчас, не предлагай" in prompt
