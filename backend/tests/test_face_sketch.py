from pathlib import Path

import pytest

from app.infrastructure.razbor.pdf_style import _SKETCH, care_face_svg, face, face_svg, sketch

SHAPES = ["oval", "round", "square", "heart", "diamond", "oblong"]
MK = {
    "shades": [
        {"id": "base", "colors": [{"hex": "#F3D5BE"}]},
        {"id": "blush", "colors": [{"hex": "#F28B82"}]},
        {"id": "eyes", "colors": [{"hex": "#A67B5B"}]},
        {"id": "lips", "colors": [{"hex": "#C4455C"}]},
        {"id": "brows", "colors": [{"hex": "#5A3D2C"}]},
    ]
}


def test_лицо_одно_на_все_формы_а_зоны_у_каждой_свои() -> None:
    assert set(_SKETCH["shapes"]) == set(SHAPES)
    drawn = [face_svg(s, MK) for s in SHAPES]
    assert len(set(drawn)) == len(SHAPES)
    outline = face()["outline"]
    assert all(f'd="{outline}"' in svg for svg in drawn)
    assert len({care_face_svg(s) for s in SHAPES}) == 1


def test_зоны_лежат_внутри_лица() -> None:
    # Грубая проверка по рамке лица: центры пятен внутри контура с запасом на их размер.
    for shape in SHAPES:
        sk = sketch(shape)
        for z in [*sk["shade"], *sk["light"], *sk["blush"]]:
            assert 24 + z["rx"] * 0.3 <= z["cx"] <= 96 - z["rx"] * 0.3, (shape, z)
            assert 22 <= z["cy"] <= 128, (shape, z)


def test_номера_зон_на_холсте() -> None:
    for key in ("badges", "care_badges"):
        assert len(face()[key]) == 4
        for x, y in face()[key]:
            assert 5 <= x <= 115
            assert 5 <= y <= 145


def test_неизвестная_форма_рисуется_как_овал() -> None:
    assert face_svg("nope", MK) == face_svg("oval", MK)
    assert care_face_svg("") == care_face_svg("oval")


def test_схема_на_сайте_и_в_pdf_один_файл() -> None:
    web = Path(__file__).resolve().parents[2] / "frontend/src/features/order/face-sketch.json"
    if not web.exists():  # образ backend без папки frontend
        pytest.skip("нет frontend рядом")
    pdf = (
        Path(__file__).resolve().parents[1]
        / "app/infrastructure/razbor/assets/catalog/face-sketch.json"
    )
    assert web.read_text(encoding="utf-8") == pdf.read_text(encoding="utf-8")
