# ruff: noqa: E501
"""Страницы PDF с образами и макияжем. Рисунки вещей и лица простые, в SVG, цвета из отчёта."""

import base64
from html import escape
from typing import Any

INK = "#1b1320"

_GARMENT = {
    "top": "M30 14 L42 10 Q50 18 58 10 L70 14 L90 32 L80 44 L72 38 L72 90 L28 90 L28 38 L20 44 L10 32 Z",
    "shirt": "M30 12 L44 8 L50 20 L56 8 L70 12 L88 40 L78 46 L72 36 L72 92 L28 92 L28 36 L22 46 L12 40 Z",
    "jacket": "M28 10 L44 8 L50 40 L56 8 L72 10 L90 30 L84 94 L60 94 L50 40 L40 94 L16 94 L10 30 Z",
    "pants": "M28 6 H72 L78 94 H56 L50 34 L44 94 H22 Z",
    "skirt": "M32 10 H68 L86 90 Q50 98 14 90 Z",
    "dress": "M38 6 L44 6 Q50 14 56 6 L62 6 L64 30 L58 40 L84 94 H16 L42 40 L36 30 Z",
    "shoes": "M10 62 Q12 44 26 46 L38 56 Q60 60 70 66 Q78 72 74 78 H12 Z M40 72 Q46 60 60 62 L72 70 Q92 74 90 84 H40 Z",
    "bag": "M18 38 H82 V76 Q82 86 72 86 H28 Q18 86 18 76 Z",
    "scarf": "M20 20 Q50 40 80 20 L74 34 Q50 52 26 34 Z M40 42 L34 90 H48 L52 46 M56 44 L62 86 H74 L64 40",
}
_EXTRA = {
    "shirt": '<path d="M50 20 V92" stroke="#1b1320" stroke-width="2"/>',
    "bag": '<path d="M34 40 Q34 16 50 16 Q66 16 66 40" fill="none" stroke="#1b1320" stroke-width="3"/>',
}

_FACE = {
    "oval": "M60 18 C88 18 104 44 104 76 C104 112 84 134 60 134 C36 134 16 112 16 76 C16 44 32 18 60 18 Z",
    "round": "M60 22 C92 22 108 46 108 78 C108 110 88 132 60 132 C32 132 12 110 12 78 C12 46 28 22 60 22 Z",
    "square": "M24 30 Q24 18 40 18 H80 Q96 18 96 30 V104 Q96 124 78 130 Q60 136 42 130 Q24 124 24 104 Z",
    "heart": "M60 22 C96 16 108 42 104 70 C100 100 78 126 60 136 C42 126 20 100 16 70 C12 42 24 16 60 22 Z",
    "diamond": "M60 14 C76 18 86 34 104 70 C96 104 78 128 60 136 C42 128 24 104 16 70 C34 34 44 18 60 14 Z",
    "oblong": "M60 12 C84 12 98 32 98 66 V94 C98 120 82 138 60 138 C38 138 22 120 22 94 V66 C22 32 36 12 60 12 Z",
}


def _svg_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _hex(v: object) -> str:
    s = v if isinstance(v, str) else ""
    ok = len(s) == 7 and s.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in s[1:])
    return s if ok else "#cccccc"


def garment_svg(kind: str, color: str) -> str:
    d = _GARMENT.get(kind, _GARMENT["top"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{_EXTRA.get(kind, "")}'
        f'<path d="{d}" fill="{_hex(color)}" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/></svg>'
    )


def face_svg(shape: str, mk: dict[str, Any]) -> str:
    shades = {
        z.get("id"): z.get("colors") or [] for z in mk.get("shades", []) if isinstance(z, dict)
    }

    def c(zone: str, i: int = 0) -> str:
        cols = shades.get(zone) or []
        return _hex(cols[min(i, len(cols) - 1)].get("hex")) if cols else "#cccccc"

    d = _FACE.get(shape, _FACE["oval"])
    lab = 'font-family="Montserrat" font-weight="700" font-size="9" fill="#1b1320"'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 150">
<path d="{d}" fill="{c("base", 0)}" stroke="{INK}" stroke-width="2.5"/>
<path d="M32 58 Q42 50 52 56" stroke="{c("brows")}" stroke-width="4" fill="none" stroke-linecap="round"/>
<path d="M68 56 Q78 50 88 58" stroke="{c("brows")}" stroke-width="4" fill="none" stroke-linecap="round"/>
<ellipse cx="43" cy="68" rx="8" ry="4" fill="{c("eyes")}" opacity=".8"/><ellipse cx="77" cy="68" rx="8" ry="4" fill="{c("eyes")}" opacity=".8"/>
<ellipse cx="34" cy="90" rx="10" ry="6" fill="{c("blush")}" opacity=".75"/><ellipse cx="86" cy="90" rx="10" ry="6" fill="{c("blush")}" opacity=".75"/>
<path d="M24 82 Q28 102 40 114" stroke="{c("brows")}" stroke-width="5" opacity=".3" fill="none"/>
<path d="M96 82 Q92 102 80 114" stroke="{c("brows")}" stroke-width="5" opacity=".3" fill="none"/>
<path d="M48 108 Q60 117 72 108 Q60 103 48 108" fill="{c("lips")}" stroke="{INK}" stroke-width="1.5"/>
<text x="54" y="47" {lab}>1</text><text x="4" y="94" {lab}>2</text><text x="104" y="114" {lab}>3</text><text x="58" y="129" {lab}>4</text></svg>"""


def _e(v: object) -> str:
    return escape(v if isinstance(v, str) else "")


CSS = """
.ol,.ml{display:table;table-layout:fixed;width:calc(100% + 6mm);border-spacing:3mm 0;margin:0 -3mm}
.ol>.oc,.ml>.oc{display:table-cell;vertical-align:top}
.oc{border:2px solid #1b1320;border-radius:4mm;background:#fff;padding:4mm}
.oc h3{font-family:Unbounded,sans-serif;font-weight:700;font-size:10.5pt;margin:2mm 0 2mm}
.brd{background:#fff3d6;border:1.5px solid #1b1320;border-radius:3mm;padding:2mm;font-size:0}
.brd img{width:33.3%;height:auto;display:inline-block;vertical-align:top}
.ochip{font-size:8pt;margin-top:2mm;line-height:1.5}
.ochip i{display:inline-block;width:3mm;height:3mm;border-radius:99px;border:1px solid #1b1320;vertical-align:-0.4mm;margin-right:1mm}
.why{background:#e4dbff;border:1.5px solid #1b1320;border-radius:3mm;padding:2mm 3mm;font-size:8.5pt;margin-top:3mm}
.mz{display:flex;gap:6mm}
.mz .l{flex:1.15}.mz .r{flex:1}
.zr{display:flex;justify-content:space-between;align-items:center;border-bottom:1.5px dashed #e3cfc4;padding:2mm 0}
.zr b{font-family:Unbounded,sans-serif;font-size:9pt}.zr small{display:block;font-size:8pt;color:#4a3d52}
.zr .dots{flex:none;font-size:0}.zr .dots i{display:inline-block;width:7mm;height:7mm;border-radius:99px;border:1.5px solid #1b1320;margin-left:1.5mm}
.fc{display:flex;gap:3mm;align-items:flex-start}.fc img{width:38mm;height:47.5mm;flex:none}
.fc p{font-size:8.5pt;margin:0 0 1.5mm}
.ml{margin-top:5mm}.ml .oc ol{margin:0;padding-left:4mm;font-size:8.5pt}.ml .oc li{margin-bottom:1mm}
"""


def outfits_page(report: dict[str, Any], page: int, total: int) -> str:
    outs = [o for o in report.get("outfits") or [] if isinstance(o, dict)]
    if not outs:
        return ""
    cards = ""
    for o in outs:
        items = [i for i in o.get("items") or [] if isinstance(i, dict)]
        pics = "".join(
            f'<img src="{_svg_uri(garment_svg(str(i.get("kind", "")), str(i.get("hex", ""))))}">'
            for i in items
        )
        seen: dict[str, str] = {}
        for i in items:
            seen.setdefault(str(i.get("color", "")), str(i.get("hex", "")))
        chips = "<br>".join(f'<i style="background:{_hex(h)}"></i>{_e(n)}' for n, h in seen.items())
        cards += (
            f'<div class="oc"><span class="tag">{_e(o.get("occasion"))}</span><h3>{_e(o.get("title"))}</h3>'
            f'<div class="brd">{pics}</div><div class="ochip">{chips}</div><div class="why">{_e(o.get("why"))}</div></div>'
        )
    return f"""<section class="page"><div class="logo">MyFace<i>/</i>Style</div><h1>Твои образы</h1>
<p class="sub" style="margin-bottom:5mm">Три готовых сочетания из твоей палитры: на работу, на каждый день и на вечер.</p>
<div class="ol">{cards}</div>
<p class="sub" style="margin-top:6mm">Это схема цветов, а не конкретные вещи. Фасон выбирай по форме лица и своему стилю, а цвета бери из образов: так вещи будут сочетаться между собой.</p>
<p class="note">Страница {page} из {total}.</p></section>"""


def makeup_page(report: dict[str, Any], page: int, total: int) -> str:
    mk = report.get("makeup")
    if not isinstance(mk, dict) or not mk.get("shades"):
        return ""
    face = report.get("face_shape") if isinstance(report.get("face_shape"), dict) else {}
    shape = str(face.get("id", "oval")) if isinstance(face, dict) else "oval"
    zones = "".join(
        f'<div class="zr"><div><b>{_e(z.get("name"))}</b><small>{_e(z.get("note"))}</small></div><div class="dots">'
        + "".join(f'<i style="background:{_hex(c.get("hex"))}"></i>' for c in z.get("colors") or [])
        + "</div></div>"
        for z in mk["shades"]
    )
    place = "".join(
        f"<p><b>{n}. {_e(p.get('name'))}:</b> {_e(p.get('text'))}</p>"
        for n, p in enumerate(mk.get("placement") or [], 1)
    )
    looks = "".join(
        f'<div class="oc"><h3>{_e(lk.get("title"))}</h3><ol>'
        + "".join(f"<li>{_e(s)}</li>" for s in lk.get("steps") or [])
        + "</ol></div>"
        for lk in mk.get("looks") or []
    )
    name = _e(str(face.get("name", "")).lower()) if isinstance(face, dict) else ""
    return f"""<section class="page"><div class="logo">MyFace<i>/</i>Style</div><h1>Гайд по макияжу</h1>
<p class="sub" style="margin-bottom:4mm">Оттенки под твой цветотип и схема нанесения под форму лица.</p>
<div class="mz"><div class="l"><h2>Твои оттенки</h2>{zones}</div>
<div class="r"><h2>Куда наносить</h2><p class="sub" style="font-size:8.5pt;margin-bottom:2mm">Форма лица: {name}. {_e(mk.get("goal"))}</p>
<div class="fc"><img src="{_svg_uri(face_svg(shape, mk))}"><div>{place}</div></div></div></div>
<div class="ml">{looks}</div>
<p class="note">Оттенки ориентировочные: на экране и в печати цвет может отличаться, подбирай вживую при дневном свете. Страница {page} из {total}.</p></section>"""


def care_face_svg(shape: str) -> str:
    """Мужское лицо в том же линейном стиле, что схема макияжа. Номера зон внутри контура."""
    d = _FACE.get(shape, _FACE["oval"])
    lab = 'font-family="Montserrat" font-weight="700" font-size="9" fill="#1b1320"'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 150">
<path d="M22 62 C22 28 40 12 60 12 C82 12 100 30 98 64 C90 46 78 38 60 36 C42 38 30 48 22 62 Z" fill="#3c2a22" stroke="{INK}" stroke-width="2"/>
<path d="{d}" fill="#F1D2B8" stroke="{INK}" stroke-width="2.5"/>
<path d="M24 58 C28 30 42 16 60 16 C80 16 94 32 96 58 C86 42 74 34 60 34 C46 34 34 42 24 58 Z" fill="#3c2a22" stroke="{INK}" stroke-width="1.6"/>
<path d="M32 58 Q42 50 52 56" stroke="#5a3d2c" stroke-width="4.5" fill="none" stroke-linecap="round"/>
<path d="M68 56 Q78 50 88 58" stroke="#5a3d2c" stroke-width="4.5" fill="none" stroke-linecap="round"/>
<ellipse cx="43" cy="68" rx="7" ry="3.6" fill="#6b5344"/><ellipse cx="77" cy="68" rx="7" ry="3.6" fill="#6b5344"/>
<path d="M56 78 Q60 92 64 78" fill="none" stroke="#c9a48c" stroke-width="1.6"/>
<path d="M50 108 Q60 114 70 108" fill="none" stroke="#b5796c" stroke-width="2.2" stroke-linecap="round"/>
<path d="M28 96 Q34 124 60 132 Q86 124 92 96" fill="#c4a48a" opacity=".45"/>
<text x="56" y="48" {lab}>1</text><text x="24" y="92" {lab}>2</text><text x="88" y="104" {lab}>3</text><text x="57" y="126" {lab}>4</text></svg>"""


def care_page(report: dict[str, Any], page: int, total: int) -> str:
    care = report.get("care")
    if not isinstance(care, dict) or not care.get("steps"):
        return ""
    face = report.get("face_shape") if isinstance(report.get("face_shape"), dict) else {}
    shape = str(face.get("id", "oval")) if isinstance(face, dict) else "oval"
    steps = "".join(
        f'<div class="zr"><div><b>{_e(z.get("name"))}</b><small>{_e(z.get("note"))}</small></div></div>'
        for z in care.get("steps") or []
        if isinstance(z, dict)
    )
    place = "".join(
        f"<p><b>{n}. {_e(p.get('name'))}:</b> {_e(p.get('text'))}</p>"
        for n, p in enumerate(care.get("placement") or [], 1)
        if isinstance(p, dict)
    )
    routines = "".join(
        f'<div class="oc"><h3>{_e(lk.get("title"))}</h3><ol>'
        + "".join(f"<li>{_e(step)}</li>" for step in lk.get("steps") or [])
        + "</ol></div>"
        for lk in care.get("routines") or []
        if isinstance(lk, dict)
    )
    name = _e(str(face.get("name", "")).lower()) if isinstance(face, dict) else ""
    return f"""<section class="page"><div class="logo">MyFace<i>/</i>Style</div><h1>Уход за лицом</h1>
<p class="sub" style="margin-bottom:4mm">Шаги под твой цветотип и схема зон под форму лица.</p>
<div class="mz"><div class="l"><h2>Твои шаги</h2>{steps}</div>
<div class="r"><h2>Зоны ухода</h2><p class="sub" style="font-size:8.5pt;margin-bottom:2mm">Форма лица: {name}. {_e(care.get("goal"))}</p>
<div class="fc"><img src="{_svg_uri(care_face_svg(shape))}"><div>{place}</div></div></div></div>
<div class="ml">{routines}</div>
<p class="note">Рекомендации по уходу, не назначение врача. Страница {page} из {total}.</p></section>"""
