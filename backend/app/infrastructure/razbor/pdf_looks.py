# ruff: noqa: E501
"""PDF нового разбора: сетка «сейчас + 8 образов», кто ты, страница на каждые два образа, макияж."""

import base64
import io
from html import escape
from typing import Any

from PIL import Image, ImageOps

from app.domain.razbor.entities import MAKEUP_MAP
from app.infrastructure.razbor.pdf_style import care_page, makeup_page

DARKEN = {"color_drenching", "tone_on_tone", "tortoiseshell"}

CSS = """
.strip{width:100%;border-collapse:separate;border-spacing:0;table-layout:fixed;margin:1mm 0 0}
.strip td.c{height:13mm;border-top:2px solid #1b1320;border-bottom:2px solid #1b1320;padding:0}
.strip td.c.f{border-left:2px solid #1b1320;border-radius:3mm 0 0 3mm}
.strip td.c.l{border-right:2px solid #1b1320;border-radius:0 3mm 3mm 0}
.strip td.c.f.l{border-radius:3mm}
.strip.s td.c{height:9mm}
.strip td.t{padding:1.2mm 0.5mm 2.5mm;text-align:center;font-size:8.5pt;line-height:1.15;color:#4a3d52;vertical-align:top}
.sub2{color:#4a3d52;font-size:10pt;margin:0 0 4mm}
.g9{width:100%;border-collapse:separate;border-spacing:2.5mm;margin:0 -2.5mm}
.g9 td{position:relative;padding:0;width:33.3%}
.g9 img{width:56mm;height:74.6mm;object-fit:cover;border:2px solid #1b1320;border-radius:3mm;display:block}
.g9 .n{position:absolute;left:2mm;top:2mm;background:#ffd84d;border:1.5px solid #1b1320;border-radius:99px;padding:0 2.5mm;font-weight:800;font-size:8.5pt}
.cards{display:flex;gap:5mm;margin-bottom:5mm}
.cards .box{flex:1;margin:0}
.lk{display:flex;gap:6mm;height:126mm;margin-top:4mm}
.lk img{width:72mm;height:96mm;object-fit:cover;border:2px solid #1b1320;border-radius:4mm;flex:none}
.lk .t{flex:1;font-size:9.5pt}
.lk .ln{font-size:8pt;color:#6b5d72;text-transform:uppercase;letter-spacing:.1em}.lk .ask{font-size:8pt;font-weight:700;text-transform:uppercase;letter-spacing:.08em;margin:1mm 0 0}
.lk h2{font-size:12pt;margin:1mm 0 2mm}
.lk h3{font-size:8.5pt;margin:3mm 0 1mm;text-transform:uppercase;letter-spacing:.06em;color:#6b5d72}
.lk p{margin:0 0 1.5mm}
.dt{display:inline-block;width:8mm;height:8mm;border-radius:99px;border:1.5px solid #1b1320;margin-right:2mm}
.say{border:2px solid #1b1320;border-radius:3mm;background:#ffd84d;padding:2.5mm 3mm;margin-top:3mm}
.warn{color:#9a3b2c;font-size:8.5pt}
.g4{width:100%;border-collapse:separate;border-spacing:4mm 1mm;margin:0 -4mm;page-break-inside:avoid}
.g4 td{width:50%;padding:0;vertical-align:top}
.g4 img{width:74mm;height:98mm;object-fit:cover;border:2px solid #1b1320;border-radius:3mm;display:block}
.g4 .cap{font-size:9pt;margin:1.5mm 0 2mm;line-height:1.25}
"""


def _e(v: object) -> str:
    return escape(v if isinstance(v, str) else str(v) if isinstance(v, int) else "")


def _join(*parts: object) -> str:
    """Склеивает фразы из каталога и модели, ставя точку там, где её нет."""
    out = []
    for p in parts:
        t = p.strip() if isinstance(p, str) else ""
        if t:
            out.append(t if t[-1] in ".!?" else t + ".")
    return escape(" ".join(out))


def _hex(v: object) -> str:
    s = v if isinstance(v, str) else ""
    ok = len(s) == 7 and s.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in s[1:])
    return s if ok else "#cccccc"


def _d(v: object) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _items(v: object) -> list[dict[str, Any]]:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _fit(data: bytes, w: int, h: int) -> str:
    src = Image.open(io.BytesIO(data))
    im = ImageOps.fit(
        ImageOps.exif_transpose(src).convert("RGB"),
        (w, h),
        Image.Resampling.LANCZOS,
        centering=(0.5, 0.4),
    )
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def mix(a: str, b: str, k: float) -> str:
    x = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    y = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(p + (q - p) * k):02x}" for p, q in zip(x, y, strict=True))


def dots(look: dict[str, Any]) -> list[str]:
    """Три цвета образа: корни, длина, концы. Затемняющие техники идут в глубину."""
    h = _hex(_d(look.get("shade")).get("hex"))
    if _d(look.get("technique")).get("id") in DARKEN:
        return [mix(h, "#000000", 0.25), h, mix(h, "#d9b98f", 0.35)]
    return [h, mix(h, "#e6d3b3", 0.45), mix(h, "#efe3cc", 0.75)]


def too_light(look: dict[str, Any], native: object) -> bool:
    level = _d(look.get("shade")).get("level")
    if not isinstance(native, int) or not isinstance(level, int):
        return False
    d = level - native
    return d >= 3 or (_d(look.get("technique")).get("id") not in DARKEN and d >= 2)


def master(look: dict[str, Any]) -> str:
    s, t, c = _d(look.get("shade")), _d(look.get("technique")), _d(look.get("cut"))
    level = f" (уровень {s['level']})" if isinstance(s.get("level"), int) else ""
    cut = str(c.get("name", "")).lower()
    cut_part = cut if "стрижка" in cut else f"стрижка {cut}"
    return f"{t.get('name', '')} на базе оттенка «{s.get('name', '')}»{level}, {cut_part}."


def _look(
    i: int, look: dict[str, Any], img: str | None, native: object, why: dict[str, str]
) -> str:
    s, t, c = _d(look.get("shade")), _d(look.get("technique")), _d(look.get("cut"))
    pic = f'<img src="{img}">' if img else ""
    warn = (
        '<p class="warn">Чтобы посветлеть так сильно, обычно нужно 2-3 визита к мастеру: за один раз волосы испортятся.</p>'
        if too_light(look, native)
        else ""
    )
    reason = why.get(str(c.get("id"))) or c.get("why", "")
    asked = '<div class="ask">По вашему запросу</div>' if look.get("requested") else ""
    mismatch = (
        "<p>Это ваш запрос: по цветотипу оттенок может быть не самым выгодным.</p>"
        if look.get("requested_mismatch")
        else ""
    )
    return f"""<div class="lk">{pic}<div class="t"><div class="ln">Образ {i}</div>{asked}
<h2>{_e(s.get("name"))} · {_e(t.get("name"))}</h2><div>{"".join(f'<span class="dt" style="background:{x}"></span>' for x in dots(look))}</div>
<h3>Стрижка: {_e(c.get("name"))}</h3><p>{_join(c.get("description"), reason)}</p>
<h3>Цвет и техника</h3><p>{_join(s.get("note"), t.get("note"))}</p>{warn}{mismatch}
<div class="say"><b>Скажи мастеру:</b> {_e(master(look))}</div></div></div>"""


def _strip(items: list[dict[str, Any]], small: bool = False, per: int = 6) -> str:
    """Сплошные полосы плашек цвета по `per` в ряд, подписи под каждой."""
    items = [p for p in items if p.get("hex")]
    rows = []
    for k in range(0, len(items), per):
        row = items[k : k + per]
        cells, names = [], []
        for i, p in enumerate(row):
            cls = "c" + (" f" if i == 0 else "") + (" l" if i == len(row) - 1 else "")
            cells.append(f'<td class="{cls}" style="background:{_hex(p.get("hex"))}"></td>')
            names.append(f'<td class="t">{_e(str(p.get("name_ru", "")).lower())}</td>')
        cells += ['<td class="x"></td>'] * (per - len(row)) if k else []
        names += ['<td class="x"></td>'] * (per - len(row)) if k else []
        rows.append(
            f'<table class="strip{" s" if small else ""}"><tr>{"".join(cells)}</tr><tr>{"".join(names)}</tr></table>'
        )
    return "".join(rows)


def _avoid_text(v: object) -> str:
    """Старые разборы хранили «не у лица» словами, без цвета."""
    names = [str(x) for x in v if isinstance(x, str)] if isinstance(v, list) else []
    return f"<p>{_e(', '.join(names).lower())}.</p>" if names else ""


def _light_warning(color: dict[str, Any]) -> str:
    if color.get("light_warning") is not True:
        return ""
    return "<br><br><b>Свет на фото цветной, поэтому цветотип может быть неточным.</b>"


def _colors_pages(
    report: dict[str, Any],
    looks: list[dict[str, Any]],
    images: dict[str, bytes],
    first: int,
    total: int,
) -> list[str]:
    """Доплата «Образ в других цветах»: страница на каждый готовый набор, четыре картинки 2×2."""
    logo = '<div class="logo">MyFace<i>/</i>Style</div>'
    number = {str(lk.get("key")): i for i, lk in enumerate(looks, 1)}
    pages: list[str] = []
    for e in _items(report.get("color_sets")):
        shown = [lk for lk in _items(e.get("looks")) if lk.get("key") in images]
        if not shown:
            continue
        n = number.get(str(e.get("look")))
        cut = _d(shown[0].get("cut")).get("name", "")
        title = f"Образ {n} в других оттенках" if n else "Образ в других оттенках"
        cells = [
            f'<td><img src="{_fit(images[lk["key"]], 600, 800)}"><p class="cap"><b>{_e(_d(lk.get("shade")).get("name"))}</b> · {_e(_d(lk.get("technique")).get("name"))}<br>Мастеру: {_e(master(lk))}</p></td>'
            for lk in shown
        ]
        rows = "".join(
            "<tr>" + "".join(cells[k : k + 2]) + "</tr>" for k in range(0, len(cells), 2)
        )
        pages.append(
            f'<section class="page">{logo}<h1>{title}</h1><p class="sub2">Стрижка «{_e(cut)}», меняется только цвет волос.</p>'
            f'<table class="g4">{rows}</table><p class="note">Страница {first + len(pages)} из {total}.</p></section>'
        )
    return pages


def build_looks_html(
    report: dict[str, Any], photo: bytes, images: dict[str, bytes], head: str
) -> str:
    """Весь текст экранируется: он пришёл от модели. head: шрифты и общие стили."""
    face, color = _d(report.get("face_shape")), _d(report.get("color_type"))
    cl = _d(report.get("clothing"))
    looks = [lk for lk in _items(report.get("looks")) if lk.get("key") in images]
    native = report.get("hair_level")
    why = {str(h.get("id")): str(h.get("reason", "")) for h in _items(report.get("haircuts"))}
    thumbs = [("Сейчас", _fit(photo, 420, 560))] + [
        (str(i), _fit(images[lk["key"]], 420, 560)) for i, lk in enumerate(looks, 1)
    ]
    rows = "".join(
        "<tr>"
        + "".join(
            f'<td><img src="{u}"><span class="n">{_e(n)}</span></td>' for n, u in thumbs[k : k + 3]
        )
        + "</tr>"
        for k in range(0, len(thumbs), 3)
    )
    pairs = [looks[k : k + 2] for k in range(0, len(looks), 2)]
    mk = makeup_page(report, 0, 0) or care_page(report, 0, 0)
    colors = sum(
        1
        for e in _items(report.get("color_sets"))
        if any(lk.get("key") in images for lk in _items(e.get("looks")))
    )
    total = 2 + len(pairs) + colors + (1 if mk else 0)
    logo = '<div class="logo">MyFace<i>/</i>Style</div>'
    foot = "Рекомендации по фото, не гарантия и не услуга салона. Картинки созданы нейросетью."
    look_pages = "".join(
        f'<section class="page">{logo}'
        + "".join(
            _look(2 * n + j + 1, lk, _fit(images[lk["key"]], 600, 800), native, why)
            for j, lk in enumerate(pair)
        )
        + f'<p class="note">Страница {n + 3} из {total}.</p></section>'
        for n, pair in enumerate(pairs)
    )
    male = report.get("gender") == "male"
    details = [
        ("Вырезы", ", ".join(x for x in cl.get("necklines") or [] if isinstance(x, str))),
        (
            "Аксессуары" if male else "Серьги",
            ", ".join(
                x
                for x in (cl.get("accessories") if male else cl.get("earrings")) or []
                if isinstance(x, str)
            ),
        ),
        ("Оправы", ", ".join(x for x in cl.get("glasses") or [] if isinstance(x, str))),
    ]
    det = " ".join(f"<b>{n}:</b> {_e(v)}." for n, v in details if v)
    color_pages = "".join(_colors_pages(report, looks, images, 3 + len(pairs), total))
    mk_html = (
        (
            makeup_page(report, total, total, images.get(MAKEUP_MAP))
            or care_page(report, total, total)
        )
        if mk
        else ""
    )
    n = len(looks)
    count = f"{n} образов, подобранных под тебя" if n >= 5 else "образы, подобранные под тебя"
    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><title>MyFace Style: разбор</title>
<style>{head}{CSS}</style></head><body>
<section class="page">{logo}<h1>Твой разбор</h1>
<p class="sub2">{_e(color.get("name"))} · лицо «{_e(str(face.get("name", "")).lower())}» · {count}</p>
<table class="g9">{rows}</table><p class="note">{foot} Страница 1 из {total}.</p></section>
<section class="page">{logo}<h1>Кто ты</h1><p class="big">{_e(report.get("summary"))}</p>
<div class="cards"><div class="box"><b>Цветотип: {_e(str(color.get("name", "")).lower())}</b><br>{_e(color.get("signs"))}{_light_warning(color)}<br><br><b>Металлы:</b> {_e(color.get("metals"))}</div>
<div class="box"><b>Форма лица: {_e(str(face.get("name", "")).lower())}</b><br>{_join(face.get("signs") or face.get("note"), face.get("hair_rule"))}</div></div>
<h2>Тебе идут</h2>{_strip(_items(color.get("palette"))[:12])}
<h2 style="margin-top:3mm">Не у лица</h2>{_strip(_items(color.get("avoid"))[:6], small=True) or _avoid_text(color.get("avoid"))}
<p class="sub" style="font-size:9pt">{"Это не запрет: носи их ниже, в брюках или в сумке, а у лица держи цвета из палитры." if male else "Это не запрет: носи их ниже, в брюках, юбке или сумке, а у лица держи цвета из палитры."}</p>
<p style="margin-top:4mm">{det}</p><p class="note">Страница 2 из {total}.</p></section>
{look_pages}{color_pages}{mk_html}</body></html>"""
