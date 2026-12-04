import io
import json
from pathlib import Path

from PIL import Image
from weasyprint import HTML  # type: ignore[import-untyped]

from app.infrastructure.razbor.pdf import build_html, render_pdf


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 80), (90, 60, 50)).save(buf, "JPEG")
    return buf.getvalue()


def _report() -> dict:
    return {
        "gender": "female",
        "summary": "Мягкая <b>элегантность</b>",
        "face_shape": {"name": "Овал", "note": "Мягкие линии", "hair_rule": "Любая стрижка."},
        "color_type": {
            "name": "Тёплая осень",
            "signs": "Тёплый подтон",
            "metals": "золото",
            "makeup": "терракота",
            "palette": [{"name_ru": "Ржавый", "hex": "#B7410E"}],
            "avoid": [{"name_ru": "Чёрный", "hex": "not-a-color"}],
        },
        "haircuts": [
            {"id": f"c{i}", "name": f"Стрижка {i}", "reason": "Подходит"} for i in range(4)
        ],
        "hair_colors": [
            {"id": f"h{i}", "name": f"Оттенок {i}", "reason": "Идёт"} for i in range(3)
        ],
        "clothing": {"necklines": ["V-вырез"], "earrings": ["Капли"], "glasses": ["Овальные"]},
    }


def test_text_from_model_is_escaped() -> None:
    html = build_html(_report(), _jpeg(), {})
    assert "<b>элегантность</b>" not in html
    assert "&lt;b&gt;элегантность" in html
    assert "not-a-color" not in html


def test_pdf_has_three_a4_pages() -> None:
    pdf = render_pdf(_report(), _jpeg(), {"cut_c0": _jpeg(), "color_h0": _jpeg()})
    assert pdf.startswith(b"%PDF")
    doc = HTML(string=build_html(_report(), _jpeg(), {})).render()
    assert len(doc.pages) == 3
    assert round(doc.pages[0].width) == 794
    assert round(doc.pages[0].height) == 1123


def test_fixture_is_valid_json() -> None:
    assert json.loads(Path(__file__).parent.joinpath("fixtures/razbor_result.json").read_text())


def test_pdf_with_looks_has_four_pages_and_full_grid() -> None:
    images = {f"cut_c{i}": _jpeg() for i in range(4)}
    images |= {f"look_c{i}__h{j}": _jpeg() for i in range(4) for j in range(3)}
    html = build_html(_report(), _jpeg(), images)
    assert "Стрижки в твоих оттенках" in html
    assert html.count("<td><img") == 12
    doc = HTML(string=html).render()
    assert len(doc.pages) == 4
