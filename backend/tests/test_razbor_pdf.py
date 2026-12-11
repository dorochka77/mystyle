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


def _studio_report() -> dict:
    rep = _report()
    rep["hair_level"] = 3
    rep["looks"] = [
        {
            "key": f"studio_{i}",
            "cut": {"id": "c0", "name": "Лонг-боб", "description": "Ровный <i>срез</i>"},
            "shade": {"id": "h0", "name": "Мокко", "hex": "#6E5E54", "level": 3 + i},
            "technique": {"id": "airtouch", "name": "Эйртач", "note": "Мягко"},
        }
        for i in range(1, 9)
    ]
    return rep


def test_новый_отчёт_сетка_образы_и_фраза_мастеру() -> None:
    images = {f"studio_{i}": _jpeg() for i in range(1, 9)}
    html = build_html(_studio_report(), _jpeg(), images)
    assert "Твой разбор" in html
    assert html.count('<span class="n">') == 9
    assert html.count("Скажи мастеру") == 8
    assert "&lt;i&gt;срез" in html
    assert "2-3 визита" in html
    assert "Стрижки в твоих оттенках" not in html
    doc = HTML(string=html).render()
    assert len(doc.pages) == 6
    assert round(doc.pages[0].height) == 1123


def test_новый_отчёт_без_картинки_образ_пропускается() -> None:
    images = {f"studio_{i}": _jpeg() for i in range(1, 8)}
    html = build_html(_studio_report(), _jpeg(), images)
    assert html.count("Скажи мастеру") == 7


def test_новый_отчёт_цвета_на_лице_если_есть_drape() -> None:
    rep = _studio_report()
    rep["color_type"] = {
        "name": "Тёплая весна",
        "palette": [{"name_ru": "Коралловый", "hex": "#FF7F66"}],
        "avoid": [{"name_ru": "Чёрный", "hex": "#111111"}],
    }
    images = {f"studio_{i}": _jpeg() for i in range(1, 9)} | {"drape": _jpeg()}
    html = build_html(rep, _jpeg(), images)
    assert "Эти цвета тебе идут" in html
    assert 'fill="#FF7F66"' in html
    assert 'fill="#111111"' in html
    assert html.count("Скажи мастеру") == 8
    assert len(HTML(string=html).render().pages) == 6
    without = build_html(rep, _jpeg(), {f"studio_{i}": _jpeg() for i in range(1, 9)})
    assert "Эти цвета тебе идут" not in without
    assert "Твоя палитра" in without
