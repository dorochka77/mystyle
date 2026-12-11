# ruff: noqa: E501
"""PDF нового разбора: сетка «сейчас + 8 образов», кто ты, страница на каждые два образа, макияж."""

import base64
import io
from html import escape
from typing import Any

from PIL import Image, ImageOps

from app.infrastructure.razbor.pdf_style import care_page, makeup_page

DARKEN = {"color_drenching", "tone_on_tone", "tortoiseshell"}

CSS = """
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
.drs{width:100%;border-collapse:separate;border-spacing:2.5mm;margin:0 -2.5mm}
.drs td{padding:0;width:33.3%;text-align:center;font-size:8.5pt;font-weight:700;vertical-align:top}
.dr{position:relative;width:52mm;height:52mm;border:2px solid #1b1320;border-radius:3mm;overflow:hidden;margin:0 auto 1.2mm}
.dr img,.dr svg{position:absolute;left:0;top:0;width:52mm;height:52mm;display:block}
.drs.no td{width:25%}
.drs.no .dr{width:30mm;height:30mm}
.drs.no .dr img,.drs.no .dr svg{width:30mm;height:30mm}
.drs.no .dr:after{content:"";position:absolute;left:0;top:0;right:0;bottom:0;background:rgba(255,246,238,.15)}
"""

# Накидка под подбородком: у квадрата из framing.make_drape подбородок на 64% высоты.
CAPE = "M0,68 C22,68 34,75 50,75 C66,75 78,68 100,68 L100,100 L0,100Z"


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


def _sw(items: list[dict[str, Any]]) -> str:
    return "".join(
        f'<span class="sw"><i style="background:{_hex(p.get("hex"))}"></i><span>{_e(str(p.get("name_ru", "")).lower())}</span></span>'
        for p in items
    )


def _drapes(face: str, items: list[dict[str, Any]], cls: str = "") -> str:
    """Её лицо в накидке каждого цвета, по три (или по четыре для «осторожно») в ряд."""
    per = 4 if cls else 3
    cells = [
        f'<td><div class="dr"><img src="{face}"><svg viewBox="0 0 100 100" preserveAspectRatio="none">'
        f'<defs><linearGradient id="f{cls}{i}" x1="0" x2="1"><stop offset="0" stop-color="#000" stop-opacity=".18"/>'
        f'<stop offset=".5" stop-color="#fff" stop-opacity=".12"/><stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient></defs>'
        f'<path d="{CAPE}" fill="{_hex(p.get("hex"))}"/><path d="{CAPE}" fill="url(#f{cls}{i})"/></svg></div>'
        f"{_e(str(p.get('name_ru', '')).lower())}</td>"
        for i, p in enumerate(items)
    ]
    rows = "".join(
        "<tr>" + "".join(cells[k : k + per]) + "</tr>" for k in range(0, len(cells), per)
    )
    return f'<table class="drs {cls}">{rows}</table>'


def _light_warning(color: dict[str, Any]) -> str:
    if color.get("light_warning") is not True:
        return ""
    return "<br><br><b>Свет на фото цветной, поэтому цветотип может быть неточным.</b>"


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
    total = 2 + len(pairs) + (1 if mk else 0)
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
    mk_html = (makeup_page(report, total, total) or care_page(report, total, total)) if mk else ""
    palette, avoid = _items(color.get("palette")), _items(color.get("avoid"))
    if "drape" in images:
        face_sq = _fit(images["drape"], 480, 480)
        palette_html = f"<h2>Эти цвета тебе идут</h2>{_drapes(face_sq, palette[:6])}" + (
            f'<h2 style="margin-top:2mm">А эти лучше не у лица</h2>{_drapes(face_sq, avoid[:4], "no")}'
            if avoid
            else ""
        )
    else:
        palette_html = (
            f'<h2>Твоя палитра</h2><div class="sws">{_sw(palette)}</div>'
            f'<h2 style="margin-top:3mm">С этими цветами будь осторожнее</h2><div class="sws">{_sw(avoid)}</div>'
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
{palette_html}
<p class="sub" style="font-size:9pt">{"Это не запрет: носи их ниже, в брюках или в сумке, а у лица держи цвета из палитры." if male else "Это не запрет: носи их ниже, в брюках, юбке или сумке, а у лица держи цвета из палитры."}</p>
<p style="margin-top:4mm">{det}</p><p class="note">Страница 2 из {total}.</p></section>
{look_pages}{mk_html}</body></html>"""
