import json
from pathlib import Path

from app.infrastructure.razbor import mock
from app.infrastructure.razbor.engine_adapter import build_analysis

FIXTURE = Path(__file__).parent / "fixtures" / "razbor_result.json"


def test_ответ_модели_собирается_в_отчёт_и_восемь_образов() -> None:
    res = json.loads(FIXTURE.read_text(encoding="utf-8"))
    a = build_analysis(res, 12)
    keys = [j.key for j in a.jobs]
    assert keys == [f"studio_{i}" for i in range(1, 9)]
    assert a.cost_kopecks == 12
    assert all("same woman" in j.prompt and "daytime makeup" in j.prompt for j in a.jobs)
    looks = a.report["looks"]
    assert isinstance(looks, list)
    assert len(looks) == 8
    assert [lk["key"] for lk in looks] == keys
    pairs = {(lk["shade"]["id"], lk["technique"]["id"]) for lk in looks}
    assert len(pairs) == 8
    assert all(lk["shade"]["hex"].startswith("#") and lk["cut"]["name"] for lk in looks)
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
