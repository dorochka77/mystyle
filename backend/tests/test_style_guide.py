import io
import re

from PIL import Image
from weasyprint import HTML  # type: ignore[import-untyped]

from app.infrastructure.razbor import engine_adapter as ea
from app.infrastructure.razbor.pdf import build_html
from app.infrastructure.razbor.style_guide import _json, makeup, outfits, with_style_guide

CATALOG = {c["id"]: c for c in ea._catalog("color-types.json")}
TYPES = list(CATALOG)
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 80), (90, 60, 50)).save(buf, "JPEG")
    return buf.getvalue()


def _report(ctype: str = "soft_autumn", gender: str = "female") -> dict:
    return {
        "gender": gender,
        "summary": "Итог",
        "face_shape": {"id": "round", "name": "Круг", "note": "", "hair_rule": ""},
        "color_type": {"id": ctype, "name": "Тип", "palette": [], "avoid": []},
        "haircuts": [],
        "hair_colors": [],
        "clothing": {},
    }


def test_catalogs_cover_every_color_type() -> None:
    assert set(_json("outfits.json")) == set(TYPES)
    assert set(_json("makeup.json")["types"]) == set(TYPES)


def test_outfit_colors_come_from_the_type_palette() -> None:
    for ctype in TYPES:
        palette = {
            p["name_ru"]
            for p in {c["id"]: c for c in ea._catalog("color-types.json")}[ctype]["palette"]
        }
        looks = outfits(CATALOG[ctype])
        assert [o["occasion"] for o in looks] == ["Работа", "Каждый день", "Вечер"]
        for o in looks:
            for item in o["items"]:
                assert item["color"] in palette, (ctype, item)
                assert HEX.match(item["hex"])
            assert not re.search(r"\b(вы|вас|ваш\w*|ты|тебе|твой|твоя|твои)\b", o["why"].lower())


def test_makeup_steps_have_no_unfilled_placeholders() -> None:
    for ctype in TYPES:
        for shape in ("oval", "round", "square", "heart", "diamond", "oblong"):
            mk = makeup(ctype, shape)
            assert len(mk["looks"]) == 3
            assert mk["placement"]
            assert mk["goal"]
            for lk in mk["looks"]:
                for step in lk["steps"]:
                    assert "{" not in step
                    assert "}" not in step


def test_with_style_guide_adds_blocks_without_mutating() -> None:
    src = _report()
    out = with_style_guide(src)
    assert "outfits" not in src
    assert len(out["outfits"]) == 3
    assert out["makeup"]["shades"]
    assert "makeup" not in with_style_guide(_report(gender="male"))
    assert with_style_guide(_report(ctype="unknown")) == _report(ctype="unknown")


def test_pdf_gets_two_extra_pages() -> None:
    html = build_html(with_style_guide(_report()), _jpeg(), {})
    assert "Твои образы" in html
    assert "Гайд по макияжу" in html
    assert len(HTML(string=html).render().pages) == 5
