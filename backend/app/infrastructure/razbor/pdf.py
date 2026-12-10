# ruff: noqa: E501
"""PDF разбора на A4: три страницы, светлый фон, картинки на лице клиента. Собирается на сервере."""

import base64
import io
from html import escape
from pathlib import Path
from typing import Any

from PIL import Image

from app.infrastructure.razbor.pdf_looks import build_looks_html
from app.infrastructure.razbor.pdf_style import CSS as STYLE_CSS
from app.infrastructure.razbor.pdf_style import care_page, makeup_page, outfits_page

_FONTS = Path(__file__).parent / "pdf_fonts"


def _tech_name(c: dict[str, Any]) -> str:
    t = c.get("technique")
    return str(t.get("name", "")) if isinstance(t, dict) else ""


def _tech_line(c: dict[str, Any]) -> str:
    t = c.get("technique")
    if not isinstance(t, dict) or not t.get("name"):
        return ""
    return f" · {_e(str(t['name']))}<br><span class='sub'>{_e(str(t.get('note', '')))}</span>"


def _tech_th(c: dict[str, Any]) -> str:
    name = _tech_name(c)
    return f"<br><span class='tech'>{_e(name)}</span>" if name else ""


def _font_css() -> str:
    """Все шрифты статичные и целые: у переменных с unicode-range на сервере пропадали знаки и цифры."""
    out = []
    for family, name, lo, hi in (
        ("Unbounded", "unbounded-700", 100, 900),
        ("Montserrat", "montserrat-400", 100, 500),
        ("Montserrat", "montserrat-700", 600, 900),
    ):
        path = (_FONTS / f"{name}.woff2").as_uri()
        out.append(
            f"@font-face{{font-family:'{family}';font-weight:{lo} {hi};"
            f"src:url({path}) format('woff2')}}"
        )
    return "".join(out)


_CSS = """
@page { size: A4; margin: 0 }
*{box-sizing:border-box;margin:0}
body{font-family:Montserrat,sans-serif;color:#1b1320;font-size:10.5pt;line-height:1.45}
.page{width:210mm;height:297mm;padding:14mm 14mm 12mm;background:#fff5ef;page-break-after:always;overflow:hidden;position:relative}
.page:last-child{page-break-after:auto}
.logo{font-family:Unbounded,sans-serif;font-weight:700;font-size:15pt}
.logo i{color:#ff5a79;font-style:normal}
h1{font-family:Unbounded,sans-serif;font-weight:700;font-size:24pt;line-height:1.1;margin:6mm 0 3mm}
h2{font-family:Unbounded,sans-serif;font-weight:700;font-size:14pt;margin:0 0 3mm}
.tag{display:inline-block;border:2px solid #1b1320;border-radius:99px;padding:1mm 4mm;background:#ffd84d;font-weight:800;font-size:9pt}
.top{display:flex;gap:8mm;margin-top:5mm}
.top img{width:62mm;height:82.6mm;object-fit:cover;border:2px solid #1b1320;border-radius:5mm}
.top .txt{flex:1}
.sub{font-size:10pt;color:#4a3d52}
.big{font-family:Unbounded,sans-serif;font-weight:600;font-size:14pt;line-height:1.25;margin:2mm 0 4mm}
.sws{width:100%}
.sw{display:inline-block;box-sizing:border-box;width:25%;padding-right:3mm;margin:0 0 3mm;vertical-align:top;font-size:9pt;line-height:1.2}
.sw i{float:left;width:9mm;height:9mm;border-radius:2mm;border:1.5px solid #1b1320;display:block;margin-right:2mm}
.sw span{display:block;min-height:9mm;padding-top:0.5mm;overflow:hidden}
.row{display:flex;gap:6mm;flex-wrap:wrap}
.row figure{width:calc(50% - 3mm)}
.row3 figure{width:calc(33.333% - 4mm)}
.row3 figure img{width:100%;height:auto;aspect-ratio:3/4}
.row figure{display:block}
figure img{width:62mm;height:82.6mm;object-fit:cover;border:2px solid #1b1320;border-radius:4mm;display:block}
figcaption{margin-top:2mm;font-size:9.5pt}
figcaption b{display:block;font-family:Unbounded,sans-serif;font-weight:700;font-size:10pt;margin-bottom:1mm}
.box{border:2px solid #1b1320;border-radius:4mm;padding:4mm 5mm;background:#fff;margin-bottom:4mm;font-size:10pt}
.box b{font-family:Unbounded,sans-serif;font-weight:700;font-size:10pt}
.grid{border-collapse:separate;border-spacing:3mm 2.5mm;margin:0 -3mm;table-layout:fixed;width:calc(100% + 6mm)}
.grid col.c{width:30mm}
.grid th{font-family:Unbounded,sans-serif;font-weight:700;font-size:8.5pt;line-height:1.2;text-align:center;vertical-align:top;height:16mm;overflow:hidden}
.grid th .tech{font-family:Inter,sans-serif;font-weight:600;font-size:7.5pt;color:#4a3d52}
.grid td{vertical-align:middle;padding:0;text-align:center}
.grid th i{width:5mm;height:5mm;border-radius:99px;border:1.5px solid #1b1320;display:inline-block;vertical-align:middle;margin-right:1.5mm}
.grid td.cut{font-family:Unbounded,sans-serif;font-weight:700;font-size:8.5pt;width:30mm;vertical-align:middle;text-align:left}
.grid img{width:38mm;height:50.6mm;object-fit:cover;border:2px solid #1b1320;border-radius:3mm;display:block;margin:0 auto}
.shade{display:flex;gap:4mm;align-items:flex-start;margin-bottom:3mm}
.shade i{flex:none;width:10mm;height:10mm;border-radius:99px;border:1.5px solid #1b1320;display:block}
.note{position:absolute;left:14mm;right:14mm;bottom:9mm;font-size:8pt;color:#6b5d72}
"""


def _e(v: object) -> str:
    return escape(v if isinstance(v, str) else "")


def _d(v: object) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _items(v: object) -> list[dict[str, Any]]:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _strs(v: object) -> list[str]:
    return [x for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


def jpeg_data_uri(data: bytes, width: int = 768) -> str:
    """Уменьшает картинку до удобного для PDF размера и встраивает её в страницу."""
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im = im.resize((width, max(1, int(im.height * width / im.width))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=84)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _fig(img: str | None, title: str, text: str) -> str:
    pic = f'<img src="{img}">' if img else ""
    return f"<figure>{pic}<figcaption><b>{_e(title)}</b>{_e(text)}</figcaption></figure>"


def _swatches(items: list[dict[str, Any]]) -> str:
    return "".join(
        f'<span class="sw"><i style="background:{_color(p.get("hex"))}"></i>'
        f"<span>{_e(str(p.get('name_ru', '')).lower())}</span></span>"
        for p in items
    )


def _color(v: object) -> str:
    s = v if isinstance(v, str) else ""
    ok = (
        len(s) in (4, 7) and s.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in s[1:])
    )
    return s if ok else "#cccccc"


def _sentence(parts: list[str]) -> str:
    text = ", ".join(parts)
    return (text[:1].upper() + text[1:] + ".") if text else ""


def look_key(cut: dict[str, Any], shade: dict[str, Any]) -> str:
    return f"look_{cut.get('id')}__{shade.get('id')}"


def build_html(report: dict[str, Any], photo: bytes, images: dict[str, bytes]) -> str:
    """HTML трёх страниц. Весь текст экранируется: он пришёл от модели."""
    if report.get("looks"):
        return build_looks_html(report, photo, images, _font_css() + _CSS + STYLE_CSS)
    face = _d(report.get("face_shape"))
    color = _d(report.get("color_type"))
    male = report.get("gender") == "male"
    uri = {k: jpeg_data_uri(v) for k, v in images.items()}
    face_uri = jpeg_data_uri(photo)

    cuts = _items(report.get("haircuts"))
    beards = _items(report.get("beards"))
    shades = _items(report.get("hair_colors"))
    cl = _d(report.get("clothing"))

    cut_figs = "".join(
        _fig(uri.get(f"cut_{c.get('id')}"), c.get("name", ""), c.get("reason", "")) for c in cuts
    )
    looks = any(k.startswith("look_") for k in uri)
    legacy = any(k.startswith("color_") for k in uri)
    shade_figs = "".join(
        _fig(uri.get(f"color_{c.get('id')}"), c.get("name", ""), c.get("reason", ""))
        for c in shades
    )
    shade_list = "".join(
        f'<div class="shade"><i style="background:{_color(c.get("hex"))}"></i>'
        f"<div><b>{_e(c.get('name', ''))}</b>{_tech_line(c)}<br>{_e(c.get('reason', ''))}</div></div>"
        for c in shades
    )
    shades_html = f'<div class="row row3">{shade_figs}</div>' if legacy else shade_list
    head = "".join(
        f'<th><i style="background:{_color(c.get("hex"))}"></i>{_e(c.get("name", ""))}'
        f"{_tech_th(c)}</th>"
        for c in shades
    )
    cols = '<col class="s">' * len(shades)
    rows = "".join(
        f"<tr><td class='cut'>{_e(h.get('name', ''))}</td>"
        + "".join(
            f'<td><img src="{uri[k]}"></td>' if (k := look_key(h, c)) in uri else "<td></td>"
            for c in shades
        )
        + "</tr>"
        for h in cuts
    )
    beard_figs = "".join(
        _fig(uri.get(f"beard_{b.get('id')}"), b.get("name", ""), b.get("reason", ""))
        for b in beards
    )
    cut_class = "row row3" if len(cuts) == 3 else "row"
    shape_note = _e(str(face.get("note", "")).rstrip(".")) + "." if face.get("note") else ""
    metals = str(color.get("metals", ""))
    makeup = "" if male else str(color.get("makeup", ""))
    metal_text = ". ".join(x[:1].upper() + x[1:] for x in (metals, makeup) if x) + (
        "." if metals or makeup else ""
    )
    ear_name = "Аксессуары" if male else "Серьги"
    ear_key = "accessories" if male else "earrings"

    wear = [
        ("Фасоны", _sentence(_strs(cl.get("necklines")))),
        (ear_name, _sentence(_strs(cl.get(ear_key)))),
        ("Очки", _sentence(_strs(cl.get("glasses")))),
        ("Металл и макияж" if not male else "Металлы", metal_text),
    ]
    wear_html = "".join(f"<div class='box'><b>{n}</b><br>{_e(t)}</div>" for n, t in wear if t)
    avoid_cuts = _items(report.get("haircuts_avoid"))
    avoid_html = (
        "<p class='sub' style='margin-top:3mm'>Лучше не делать: "
        + _e(", ".join(str(c.get("name", "")) for c in avoid_cuts))
        + ".</p>"
        if avoid_cuts
        else ""
    )
    title = f"{_e(color.get('name', ''))}, лицо {_e(str(face.get('name', '')).lower())}"
    count = {3: "Три", 4: "Четыре"}.get(len(cuts), "Стрижки")
    cut_title = f"{count} стрижки" if len(cuts) in (3, 4) else "Стрижки"
    beard_block = (
        f"<h2 style='margin-top:6mm'>Борода и усы</h2><div class='row'>{beard_figs}</div>"
        if beards
        else ""
    )
    last = 4 if looks else 3
    extra = [f for f in (outfits_page, makeup_page, care_page) if f(report, 0, 0)]
    total = last + len(extra)
    extra_pages = "".join(f(report, last + i + 1, total) for i, f in enumerate(extra))
    looks_page = (
        f"""<section class="page"><div class="logo">MyFace<i>/</i>Style</div><h1>Стрижки в твоих оттенках</h1>
<p class="sub" style="margin-bottom:3mm">Каждая стрижка в каждом из трёх оттенков, которые тебе идут.</p>
<table class="grid"><colgroup><col class="c">{cols}</colgroup><tr><th></th>{head}</tr>{rows}</table><p class="note">Страница 3 из {total}.</p></section>"""
        if looks
        else ""
    )
    foot = "Рекомендации по фото, не гарантия и не услуга салона. Картинки созданы нейросетью."

    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><title>MyFace Style: разбор</title>
<style>{_font_css()}{_CSS}{STYLE_CSS}</style></head><body>
<section class="page"><div class="logo">MyFace<i>/</i>Style</div><span class="tag">Твой разбор</span><h1>{title}</h1>
<div class="top"><img src="{face_uri}"><div class="txt"><p class="big">{_e(report.get("summary"))}</p>
<div class="box"><b>Форма лица: {_e(str(face.get("name", "")).lower())}</b><br>{shape_note} {_e(face.get("hair_rule"))}</div>
<div class="box"><b>Цветотип: {_e(str(color.get("name", "")).lower())}</b><br>{_e(str(color.get("signs", "")).rstrip("."))}.</div></div></div>
<h2 style="margin-top:8mm">Твоя палитра</h2><div class="sws">{_swatches(_items(color.get("palette")))}</div>
<h2 style="margin-top:4mm">С этими цветами будь осторожнее</h2><div class="sws">{_swatches(_items(color.get("avoid")))}</div>
<p class="sub" style="margin-top:2mm;font-size:9pt">{'Это не запрет: рядом с лицом такие оттенки могут сделать кожу чуть тусклее. Носи их ниже, в брюках или в сумке, а у лица держи цвета из палитры.' if male else 'Это не запрет: рядом с лицом такие оттенки могут сделать кожу чуть тусклее. Носи их ниже, в брюках, юбке или сумке, а у лица держи цвета из палитры.'}</p>
<p class="note">{foot} Страница 1 из {total}.</p></section>
<section class="page"><div class="logo">MyFace<i>/</i>Style</div><h1>{cut_title}</h1><p class="sub" style="margin-bottom:5mm">Подобраны под твою форму лица и показаны на твоём лице.</p><div class="{cut_class}">{cut_figs}</div>{avoid_html}{beard_block}<p class="note">Страница 2 из {total}.</p></section>
{looks_page}<section class="page"><div class="logo">MyFace<i>/</i>Style</div><h1>Оттенки и одежда</h1><h2>Три оттенка волос</h2>{shades_html}
<h2 style="margin-top:8mm">Одежда и аксессуары</h2>{wear_html}
<p class="note">{foot} Страница {last} из {total}.</p></section>{extra_pages}</body></html>"""


def render_pdf(report: dict[str, Any], photo: bytes, images: dict[str, bytes]) -> bytes:
    from weasyprint import HTML  # type: ignore[import-untyped]

    return bytes(HTML(string=build_html(report, photo, images)).write_pdf())
