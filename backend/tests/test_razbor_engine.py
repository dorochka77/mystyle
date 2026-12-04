import json
from pathlib import Path

from app.infrastructure.razbor import mock
from app.infrastructure.razbor.engine_adapter import build_analysis

FIXTURE = Path(__file__).parent / "fixtures" / "razbor_result.json"


def test_ответ_модели_собирается_в_отчёт_и_задания_на_рисунки() -> None:
    res = json.loads(FIXTURE.read_text(encoding="utf-8"))
    a = build_analysis(res, 12)
    keys = [j.key for j in a.jobs]
    assert len(keys) == 16
    assert sum(k.startswith("cut_") for k in keys) == 4
    assert sum(k.startswith("look_") for k in keys) == 12
    assert len(set(keys)) == 16
    assert all(len(k) <= 64 for k in keys)
    assert a.cost_kopecks == 12
    assert all("identical face" in j.prompt for j in a.jobs)
    looks = [j for j in a.jobs if j.key.startswith("look_")]
    assert all(j.base in keys and j.base.startswith("cut_") for j in looks)
    assert all(j.fallback and "Hairstyle" in j.fallback for j in looks)
    shades = a.report["hair_colors"]
    assert isinstance(shades, list)
    assert all(s["hex"].startswith("#") and s["name"] for s in shades)


def test_заглушка_не_ходит_в_платные_модели() -> None:
    assert mock.check(b"x") is None
    a = mock.analyze(b"x")
    assert a.cost_kopecks == 0
    drawn = mock.draw(b"x", "p")
    assert drawn.cost_kopecks == 0
    assert drawn.data[:2] == b"\xff\xd8"
