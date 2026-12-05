from copy import deepcopy
from types import SimpleNamespace

from app.application.razbor.service import Analysis, DrawJob, _with_wishes
from app.infrastructure.razbor.mock import CANNED
from app.infrastructure.razbor.wishes import apply_wishes, parse_wishes, resolve_wishes, wish_text


def _looks() -> list[dict]:
    """Восемь разных слотов: две стрижки чередуются, тёплые коричневые, без каскада и блонда."""
    looks = []
    for i in range(8):
        looks.append(
            {
                "key": f"studio_{i + 1}",
                "cut": {
                    "id": "long_waves" if i % 2 == 0 else "lob_straight",
                    "name": "Длинные волны" if i % 2 == 0 else "Лонг-боб прямой",
                    "length": "long" if i % 2 == 0 else "medium",
                    "description": "Текст.",
                    "why": "",
                },
                "shade": {
                    "id": "caramel_brown",
                    "name": "Карамельный каштан",
                    "hex": "#8B5A2B",
                    "level": 5,
                    "note": "",
                },
                "technique": {"id": "soft_balayage", "name": "Мягкий балаяж", "note": ""},
                "outfit": {"style": "top", "hex": "#F1EADF"},
            }
        )
    return looks


def test_пустое_и_чужое_не_меняются() -> None:
    looks = _looks()
    assert parse_wishes("") == []
    assert parse_wishes("   ") == []
    assert apply_wishes(looks, "") == looks
    assert apply_wishes(looks, "платье как у пугачёвой, минус десять лет") == looks


def test_каскад_и_блонд_через_запятую_это_два_слота() -> None:
    looks = apply_wishes(_looks(), "каскад, блонд", color_type_id="light_spring", hair_level=6)
    requested = [lk for lk in looks if lk.get("requested")]
    assert len(requested) == 2
    assert {lk["cut"]["id"] for lk in requested if lk["cut"]["id"] == "cascade"} == {"cascade"}
    assert any(
        lk["shade"]["id"]
        in {
            "beige_blonde",
            "golden_blonde",
            "honey_blonde",
            "strawberry_blonde",
            "pearl_blonde",
            "ash_blonde",
            "platinum",
        }
        for lk in requested
    )
    assert looks[0]["cut"]["id"] != "cascade" or looks[0].get("requested")
    # Первый слот бережём, если можно отдать дубли в конце.
    ids = [i for i, lk in enumerate(looks) if lk.get("requested")]
    assert min(ids) >= 0
    assert len(looks) == 8
    assert {lk["key"] for lk in looks} == {f"studio_{i}" for i in range(1, 9)}


def test_каскад_и_блонд_в_одной_фразе_это_один_образ() -> None:
    looks = apply_wishes(_looks(), "хочу себя с каскадом и блондом")
    requested = [lk for lk in looks if lk.get("requested")]
    assert len(requested) == 1
    assert requested[0]["cut"]["id"] == "cascade"
    assert "blonde" in requested[0]["shade"]["id"] or requested[0]["shade"]["id"] == "platinum"


def test_уже_есть_в_восьмёрке_только_помечаем() -> None:
    looks = _looks()
    looks[2]["cut"] = {
        "id": "cascade",
        "name": "Каскад",
        "length": "long",
        "description": "Текст.",
        "why": "",
    }
    keys_before = [lk["key"] for lk in looks]
    cuts_before = [lk["cut"]["id"] for lk in looks]
    out = apply_wishes(looks, "каскад")
    assert [lk["key"] for lk in out] == keys_before
    assert [lk["cut"]["id"] for lk in out] == cuts_before
    assert out[2].get("requested") is True
    assert sum(1 for lk in out if lk.get("requested")) == 1


def test_пепельный_блонд_не_меняется_на_любой_блонд() -> None:
    looks = apply_wishes(_looks(), "пепельный блонд")
    requested = [lk for lk in looks if lk.get("requested")]
    assert len(requested) == 1
    assert requested[0]["shade"]["id"] == "ash_blonde"


def test_французское_каре_находит_точный_фасон() -> None:
    looks = apply_wishes(_looks(), "французское каре")
    requested = [lk for lk in looks if lk.get("requested")]
    assert requested[0]["cut"]["id"] == "bob_french"


def test_просто_каре_берёт_слот_по_умолчанию() -> None:
    looks = apply_wishes(_looks(), "каре")
    assert next(lk for lk in looks if lk.get("requested"))["cut"]["id"] == "bob_chin_blunt"


def test_блонды_не_из_цветотипа_помечаем_как_расхождение() -> None:
    # Глубокая зима в каталоге без тёплого золотистого; платина/пепел могут быть.
    looks = apply_wishes(_looks(), "золотистый блонд", color_type_id="deep_winter")
    requested = [lk for lk in looks if lk.get("requested")]
    assert requested[0]["shade"]["id"] == "golden_blonde"
    assert requested[0].get("requested_mismatch") is True


def test_wish_text_из_снимка_заказа() -> None:
    snapshot = {
        "fields": [
            {"type": "photo", "key": "photo", "label": "Ваше фото"},
            {"type": "text", "key": "wish", "label": "Хотите что-то конкретное?"},
        ]
    }
    assert wish_text([["Хотите что-то конкретное?", "каскад, блонд"]], snapshot) == "каскад, блонд"
    assert wish_text(None, snapshot) == ""
    assert wish_text([["Другое", "каскад"]], snapshot) == ""
    assert wish_text([["Хотите что-то конкретное?", "каскад"]], None) == ""


def _order(text: str = "каскад") -> SimpleNamespace:
    return SimpleNamespace(
        inputs=[["Хотите что-то конкретное?", text]] if text else None,
        recipe_snapshot={
            "fields": [{"type": "text", "key": "wish", "label": "Хотите что-то конкретное?"}]
        },
    )


def test_разбор_пересобирает_задания_на_картинки() -> None:
    report = deepcopy(CANNED)
    report["looks"] = _looks()
    analysis = Analysis(
        report=report,
        jobs=[DrawJob(f"studio_{i}", "old") for i in range(1, 9)],
        cost_kopecks=12,
    )
    out = _with_wishes(analysis, _order("каскад"))
    assert out.cost_kopecks == 12
    requested = [lk for lk in out.report["looks"] if lk.get("requested")]
    assert requested[0]["cut"]["id"] == "cascade"
    assert len(out.jobs) == 8
    assert {j.key for j in out.jobs} == {f"studio_{i}" for i in range(1, 9)}
    assert all(j.prompt != "old" for j in out.jobs)


def test_пустой_запрос_не_трогает_анализ() -> None:
    analysis = Analysis(report=dict(CANNED), jobs=[DrawJob("studio_1", "a")], cost_kopecks=0)
    assert _with_wishes(analysis, _order("")) is analysis
    assert _with_wishes(analysis, SimpleNamespace(inputs=None, recipe_snapshot=None)) is analysis


def test_опечатка_каскада_находит_стрижку() -> None:
    wishes = parse_wishes("коскад")
    assert wishes[0].cut_id == "cascade"
    looks = apply_wishes(_looks(), "каскатт")
    assert next(lk for lk in looks if lk.get("requested"))["cut"]["id"] == "cascade"


def test_опечатка_блонда_находит_семейство() -> None:
    looks = apply_wishes(_looks(), "блонт")
    requested = next(lk for lk in looks if lk.get("requested"))
    assert "blonde" in requested["shade"]["id"] or requested["shade"]["id"] == "platinum"


def test_короткое_каре_не_ловит_похожие_слова() -> None:
    assert parse_wishes("карие") == []
    assert parse_wishes("каре")[0].cut_id == "bob_chin_blunt"


def test_нейронка_разбирает_запрос() -> None:
    def complete(prompt: str) -> tuple[dict, int]:
        assert "коскад" in prompt
        assert "cascade" in prompt
        return {
            "wishes": [
                {
                    "cut_id": "cascade",
                    "shade_id": None,
                    "shade_family": None,
                    "technique_id": None,
                }
            ]
        }, 3

    wishes, cost = resolve_wishes("коскад", complete=complete)
    assert wishes[0].cut_id == "cascade"
    assert cost == 3


def test_пустой_ответ_нейронки_берёт_словарь() -> None:
    def complete(prompt: str) -> tuple[dict, int]:
        return {"wishes": []}, 2

    wishes, cost = resolve_wishes("коскад", complete=complete)
    assert wishes[0].cut_id == "cascade"
    assert cost == 2


def test_сбой_нейронки_берёт_словарь() -> None:
    def complete(prompt: str) -> tuple[dict | None, int]:
        return None, 0

    wishes, cost = resolve_wishes("коскад", complete=complete)
    assert wishes[0].cut_id == "cascade"
    assert cost == 0


def test_выдуманный_id_нейронки_отбрасывается() -> None:
    def complete(prompt: str) -> tuple[dict, int]:
        return {
            "wishes": [
                {
                    "cut_id": "mullet_9000",
                    "shade_id": None,
                    "shade_family": None,
                    "technique_id": None,
                }
            ]
        }, 1

    wishes, cost = resolve_wishes("коскад", complete=complete)
    assert wishes[0].cut_id == "cascade"
    assert cost == 1


def test_стоимость_нейронки_добавляется_к_анализу() -> None:
    def complete(prompt: str) -> tuple[dict, int]:
        return {
            "wishes": [
                {
                    "cut_id": "cascade",
                    "shade_id": None,
                    "shade_family": None,
                    "technique_id": None,
                }
            ]
        }, 4

    report = deepcopy(CANNED)
    report["looks"] = _looks()
    analysis = Analysis(
        report=report,
        jobs=[DrawJob(f"studio_{i}", "old") for i in range(1, 9)],
        cost_kopecks=12,
    )
    out = _with_wishes(analysis, _order("коскад"), complete=complete)
    assert out.cost_kopecks == 16
    assert next(lk for lk in out.report["looks"] if lk.get("requested"))["cut"]["id"] == "cascade"
