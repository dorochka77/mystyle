"""Карта макияжа на лучшем образе клиента: мягкие зоны по точкам лица MediaPipe.

Рисуется один раз в воркере (там уже загружена модель точек), хранится рядом с картинками
разбора под ключом makeup_map и показывается и на сайте, и в PDF. Не нашли лицо или точки,
возвращаем None: тогда сайт и PDF рисуют нейтральную схему лица.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT_W, OUT_H = 960, 1200
FONT = Path(__file__).resolve().parents[1] / "generation" / "assets" / "LiberationSans-Bold.ttf"

# Контур лица MediaPipe по часовой стрелке (для маски, чтобы пятна не выходили за лицо).
FACE_OVAL = [
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377,
    152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109,
]  # fmt: skip
# Пары точек: левая на картинке (правая сторона лица человека) и зеркальная.
PAIRS = {
    "edge": (234, 454),  # край лица на уровне скул
    "ear_low": (93, 323),
    "temple": (127, 356),
    "temple_up": (162, 389),
    "brow_corner": (21, 251),
    "forehead_corner": (54, 284),
    "forehead": (103, 332),
    "cheek_high": (50, 280),
    "apple": (205, 425),
    "mouth": (61, 291),
    "jaw_angle": (172, 397),
    "jaw_mid": (150, 379),
    "jaw_low": (176, 400),
    "brow_tail": (70, 300),
    "brow_peak": (105, 334),
    "brow_inner": (107, 336),
    "brow_mid": (63, 293),
}

INK = (27, 19, 32)


@dataclass(frozen=True)
class Spot:
    """Мягкое пятно: эллипс с центром, полуосями и наклоном (градусы)."""

    kind: str  # shade | light | blush
    cx: float
    cy: float
    rx: float
    ry: float
    angle: float = 0.0
    strength: float = 1.0
    clip: bool = True


def _at(
    kind: str,
    c: np.ndarray,
    rx: float,
    ry: float,
    angle: float = 0.0,
    strength: float = 1.0,
    clip: bool = True,
) -> Spot:
    return Spot(kind, float(c[0]), float(c[1]), rx, ry, angle, strength, clip)


@dataclass(frozen=True)
class Plan:
    spots: list[Spot]
    brows: list[list[tuple[float, float]]]
    badges: list[tuple[float, float]]


def _hex(v: object, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    s = v if isinstance(v, str) else ""
    if len(s) == 7 and s.startswith("#"):
        try:
            return int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16)
        except ValueError:
            return fallback
    return fallback


def detect(rgb: np.ndarray) -> np.ndarray | None:
    """478 точек самого крупного лица в пикселях или None."""
    import mediapipe as mp

    from app.infrastructure.razbor.engine import measure

    h, w = rgb.shape[:2]
    res = measure.lm().detect(
        mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
    )
    if not res.face_landmarks:
        return None
    faces = [np.array([[p.x * w, p.y * h] for p in f]) for f in res.face_landmarks]
    pts = max(faces, key=lambda p: float(np.ptp(p[:, 0]) * np.ptp(p[:, 1])))
    return pts if len(pts) >= 468 else None


def crop_box(pts: np.ndarray, w: int, h: int) -> tuple[float, float, float, float]:
    """Кадр 4:5 голова и плечи вокруг лица, внутри картинки."""
    top, chin = pts[10], pts[152]
    fh = float(np.hypot(*(chin - top)))
    ch = fh * 1.72
    cw = ch * OUT_W / OUT_H
    cx = float(pts[FACE_OVAL, 0].mean())
    y0 = float(top[1]) - fh * 0.36
    if cw > w or ch > h:
        k = min(w / cw, h / ch)
        cw, ch = cw * k, ch * k
    x0 = min(max(cx - cw / 2, 0.0), w - cw)
    y0 = min(max(y0, 0.0), h - ch)
    return x0, y0, cw, ch


def _lerp(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
    return np.asarray(a + (b - a) * t)


def _streak(
    kind: str, a: np.ndarray, b: np.ndarray, width: float, strength: float = 1.0, clip: bool = True
) -> Spot:
    c = (a + b) / 2
    d = b - a
    return Spot(
        kind,
        float(c[0]),
        float(c[1]),
        float(np.hypot(*d)) / 2,
        width / 2,
        math.degrees(math.atan2(d[1], d[0])),
        strength,
        clip,
    )


def plan(pts: np.ndarray, shape: str) -> Plan:
    """Где лежат зоны на этом лице. Правила по форме лица, расстояния в долях ширины лица."""
    P = pts
    u = float(np.hypot(*(P[454] - P[234])))
    center = (P[234] + P[454]) / 2
    down = (P[152] - P[10]) / float(np.hypot(*(P[152] - P[10])))
    side_out = (P[454] - P[234]) / u  # вправо по лицу

    def pt(name: str, side: int) -> np.ndarray:
        return np.asarray(P[PAIRS[name][0 if side < 0 else 1]])

    def inward(p: np.ndarray, side: int, k: float) -> np.ndarray:
        return np.asarray(p - side * side_out * (k * u))

    spots: list[Spot] = []
    for s in (-1, 1):
        apple = _lerp(pt("cheek_high", s), pt("apple", s), 0.55)
        hollow = inward(_lerp(pt("edge", s), pt("ear_low", s), 0.6), s, 0.045)
        if shape == "oval":
            spots.append(
                _streak(
                    "shade",
                    hollow,
                    _lerp(hollow, pt("mouth", s), 0.45) - down * 0.02 * u,
                    0.065 * u,
                    0.85,
                )
            )
            spots.append(
                _at("blush", _lerp(apple, pt("temple", s), 0.12), 0.095 * u, 0.06 * u, s * -18)
            )
        elif shape == "round":
            spots.append(
                _streak(
                    "shade", hollow, _lerp(hollow, pt("mouth", s), 0.52) - down * 0.02 * u, 0.07 * u
                )
            )
            spots.append(
                _streak(
                    "shade",
                    inward(pt("forehead_corner", s), s, 0.04),
                    inward(pt("temple_up", s), s, 0.035),
                    0.075 * u,
                    0.85,
                )
            )
            c = _lerp(apple, pt("temple", s), 0.32)
            d = pt("temple", s) - apple
            spots.append(
                Spot(
                    "blush",
                    float(c[0]),
                    float(c[1]),
                    0.11 * u,
                    0.045 * u,
                    math.degrees(math.atan2(d[1], d[0])) + (180 if s < 0 else 0),
                )
            )
        elif shape == "square":
            j = inward(pt("jaw_angle", s), s, 0.05) - down * 0.01 * u
            spots.append(
                _streak("shade", j - down * 0.06 * u, _lerp(j, pt("jaw_mid", s), 0.6), 0.09 * u)
            )
            spots.append(
                _at(
                    "shade",
                    inward(pt("forehead_corner", s), s, 0.045),
                    0.05 * u,
                    0.07 * u,
                    s * 25,
                    0.8,
                )
            )
            spots.append(_at("blush", apple, 0.07 * u, 0.065 * u))
        elif shape == "heart":
            spots.append(
                _streak(
                    "shade",
                    inward(pt("forehead_corner", s), s, 0.04),
                    inward(pt("temple_up", s), s, 0.035),
                    0.08 * u,
                )
            )
            spots.append(_at("blush", (_lerp(apple, pt("mouth", s), 0.2)), 0.085 * u, 0.055 * u))
        elif shape == "diamond":
            spots.append(
                _streak(
                    "shade",
                    inward(pt("temple", s), s, 0.035),
                    inward(pt("ear_low", s), s, 0.035),
                    0.075 * u,
                )
            )
            spots.append(
                _at(
                    "blush",
                    (_lerp(apple, pt("ear_low", s), 0.25) + down * 0.035 * u),
                    0.1 * u,
                    0.04 * u,
                )
            )
        else:  # oblong
            spots.append(_at("blush", _lerp(apple, pt("edge", s), 0.3), 0.13 * u, 0.045 * u))
    if shape == "heart":
        spots.append(_at("light", _lerp(P[152], P[17], 0.38), 0.075 * u, 0.045 * u))
    elif shape == "diamond":
        spots.append(_at("light", (P[151] + down * 0.02 * u), 0.12 * u, 0.055 * u))
        spots.append(_at("light", _lerp(P[152], P[17], 0.38), 0.07 * u, 0.04 * u))
    elif shape == "oblong":
        spots.append(_at("shade", (P[10] + down * 0.02 * u), 0.26 * u, 0.05 * u, 0, 0.9))
        spots.append(_at("shade", (P[152] - down * 0.005 * u), 0.15 * u, 0.04 * u, 0, 0.9, False))

    # Брови: тонкая пунктирная подсказка формы над бровью клиента.
    style = {"round": "angled", "square": "arch", "diamond": "straight", "oblong": "straight"}.get(
        shape, "soft"
    )
    lift = {"angled": 0.03, "arch": 0.022, "soft": 0.016, "straight": 0.004}[style]
    brows = []
    for s in (-1, 1):
        inner, tail = pt("brow_inner", s), pt("brow_tail", s)
        up = -down * 0.012 * u
        a = inner + up
        c = tail + up - down * (0.01 if style != "straight" else -0.004) * u
        m = _lerp(a, c, 0.62) - down * lift * u
        if style == "angled":
            line = [a, m, c]
        else:
            line = [
                tuple(((1 - t) ** 2) * a + 2 * (1 - t) * t * (2 * m - (a + c) / 2) + t * t * c)
                for t in np.linspace(0, 1, 14)
            ]
        brows.append([(float(p[0]), float(p[1])) for p in line])

    left_blush = next((sp for sp in spots if sp.kind == "blush" and sp.cx < center[0]), None)
    right_zone = next(
        (sp for sp in spots if sp.kind == "shade" and sp.cx > center[0]),
        next((sp for sp in spots if sp.kind in ("shade", "light")), None),
    )
    # Номер 1 у самой брови: над серединой левой брови, рядом с пунктиром формы.
    b1 = _lerp(pt("brow_inner", -1), pt("brow_tail", -1), 0.5) - down * B1_LIFT * u
    b2 = (
        np.array([left_blush.cx - left_blush.rx - 0.07 * u, left_blush.cy])
        if left_blush
        else pt("edge", -1) - side_out * 0.06 * u
    )
    if right_zone is None:
        b3 = pt("edge", 1) + side_out * 0.06 * u
    elif right_zone.cx > center[0] + 0.1 * u:
        b3 = np.array(
            [max(right_zone.cx + right_zone.rx * 0.6, float(P[454][0])) + 0.06 * u, right_zone.cy]
        )
    else:
        b3 = np.array([right_zone.cx + right_zone.rx + 0.06 * u, right_zone.cy])
    b4 = pt("mouth", 1) + side_out * 0.075 * u
    return Plan(spots, brows, [(float(b[0]), float(b[1])) for b in (b1, b2, b3, b4)])


def _ellipse_mask(size: tuple[int, int], sp: Spot, blur: float) -> np.ndarray:
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = math.radians(sp.angle)
    dx, dy = xx - sp.cx, yy - sp.cy
    x = dx * math.cos(a) + dy * math.sin(a)
    y = -dx * math.sin(a) + dy * math.cos(a)
    r = np.sqrt((x / max(sp.rx, 1)) ** 2 + (y / max(sp.ry, 1)) ** 2)
    # Плавный край: 1 в центре, 0 к краю и чуть дальше, без жёсткой границы.
    return np.asarray(np.clip((1.2 - r) / 0.9, 0, 1) ** 1.3)


B1_LIFT = 0.095
COLORS = {
    "shade": (88, 58, 48),
    "light": (255, 250, 240),
}
GAIN = {"shade": 3.0, "light": 3.4, "blush": 2.4}
# Тёплый тон света: на светлой коже белый почти не виден, поэтому свет чуть золотистый.
LIGHT_TINT = np.array((255, 236, 196), np.float32) / 255.0
ALPHA = {
    "shade": 1.0,
    "light": 0.85,
    "blush": 0.95,
}


def render(
    image: bytes, shape: str, blush_hex: str | None = None, brow_hex: str | None = None
) -> bytes | None:
    """JPEG 960×1200 с мягкими зонами и номерами 1–4, либо None, если лица не нашли."""
    try:
        with Image.open(io.BytesIO(image)) as im:
            src = im.convert("RGB")
    except Exception:
        return None
    rgb = np.asarray(src)
    pts = detect(rgb)
    if pts is None:
        return None
    x0, y0, cw, ch = crop_box(pts, src.width, src.height)
    crop = src.crop((round(x0), round(y0), round(x0 + cw), round(y0 + ch))).resize(
        (OUT_W, OUT_H), Image.Resampling.LANCZOS
    )
    k = OUT_W / cw
    P = (pts - np.array([x0, y0])) * k
    pl = plan(P, shape)
    return compose(crop, P, pl, blush_hex, brow_hex)


def compose(
    crop: Image.Image, P: np.ndarray, pl: Plan, blush_hex: str | None, brow_hex: str | None
) -> bytes:
    size = crop.size
    img = np.asarray(crop).astype(np.float32) / 255.0
    oval = Image.new("L", size, 0)
    ImageDraw.Draw(oval).polygon([tuple(P[i]) for i in FACE_OVAL], fill=255)
    u = float(np.hypot(*(P[454] - P[234])))
    oval_m = np.asarray(oval.filter(ImageFilter.GaussianBlur(u * 0.02))).astype(np.float32) / 255.0
    blush = _hex(blush_hex, (232, 140, 130))
    for sp in pl.spots:
        m = _ellipse_mask(size, sp, 0)
        mm = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(u * 0.04))
        m = np.asarray(mm).astype(np.float32) / 255.0
        # Размытие срезает пик маски примерно вдвое: поднимаем его, края остаются мягкими.
        m = 1 - (1 - m) ** GAIN.get(sp.kind, 1.0)
        if sp.clip:
            m = m * oval_m
        a = (m * ALPHA.get(sp.kind, 0.4) * sp.strength)[..., None]
        if sp.kind == "shade":
            c = np.array(COLORS["shade"], np.float32) / 255.0
            img = img * (1 - a) + img * c * a
        elif sp.kind == "light":
            c = np.array(COLORS["light"], np.float32) / 255.0
            lit = 1 - (1 - img) * (1 - a * c)
            # Добавляем тёплый оттенок, чтобы свет читался и на светлой коже.
            img = lit * (1 - 0.6 * a) + LIGHT_TINT * (0.6 * a)
        elif sp.kind == "blush":
            c = np.array(blush, np.float32) / 255.0
            img = img * (1 - a) + (img * 0.08 + c * 0.92) * a
        else:
            c = np.array(COLORS[sp.kind], np.float32) / 255.0
            img = img * (1 - a) + (img * 0.4 + c * 0.6) * a
    out = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
    _overlay(out, pl, u)
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=90, optimize=True)
    return buf.getvalue()


def _overlay(out: Image.Image, pl: Plan, u: float) -> None:
    """Пунктир бровей и номера зон, сглаженные: рисуем в 2× и уменьшаем."""
    s = 2
    layer = Image.new("RGBA", (out.width * s, out.height * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    dash = max(6.0, u * 0.022) * s
    lw = max(2, round(u * 0.0075 * s))

    def dashed(pts: list[tuple[float, float]], closed: bool, alpha: int) -> None:
        if closed:
            pts = [*pts, pts[0]]
        segs: list[tuple[float, float]] = []
        for (ax, ay), (bx, by) in pairwise(pts):
            n = max(1, int(math.hypot(bx - ax, by - ay) / 2))
            segs += [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n) for i in range(n)]
        segs.append(pts[-1])
        run, on, cur = 0.0, True, [segs[0]]
        for p, q in pairwise(segs):
            run += math.hypot(q[0] - p[0], q[1] - p[1])
            cur.append(q)
            if run >= (dash if on else dash * 0.7):
                if on:
                    d.line(cur, fill=(255, 255, 255, alpha), width=lw, joint="curve")
                on, run, cur = not on, 0.0, [q]
        if on and len(cur) > 1:
            d.line(cur, fill=(255, 255, 255, alpha), width=lw, joint="curve")

    for line in pl.brows:
        dashed([(x * s, y * s) for x, y in line], False, 235)
    for sp in pl.spots:
        if sp.kind not in ("shade", "light", "blush"):
            continue
        a = math.radians(sp.angle)
        ring = []
        for t in np.linspace(0, 2 * math.pi, 48, endpoint=False):
            x, y = sp.rx * 0.95 * math.cos(t), sp.ry * 0.95 * math.sin(t)
            ring.append(
                (
                    (sp.cx + x * math.cos(a) - y * math.sin(a)) * s,
                    (sp.cy + x * math.sin(a) + y * math.cos(a)) * s,
                )
            )
        dashed(ring, True, 215)
    r = out.width * 0.04 * s
    font = ImageFont.truetype(str(FONT), int(r * 1.15))
    for n, (x, y) in enumerate(pl.badges, 1):
        x = min(max(x * s, r + 4), layer.width - r - 4)
        y = min(max(y * s, r + 4), layer.height - r - 4)
        d.ellipse(
            (x - r, y - r, x + r, y + r),
            fill=(255, 255, 255, 240),
            outline=(*INK, 255),
            width=max(2, round(r * 0.12)),
        )
        d.text((x, y), str(n), font=font, fill=(*INK, 255), anchor="mm")
    layer = layer.resize(out.size, Image.Resampling.LANCZOS)
    out.paste(layer, (0, 0), layer)


def for_report(image: bytes, report: dict[str, Any]) -> bytes | None:
    """Карта для готового отчёта: форма лица, пол и оттенок румян из гайда по макияжу."""
    from app.infrastructure.razbor.style_guide import with_style_guide

    data = with_style_guide(dict(report))
    face = data.get("face_shape") if isinstance(data.get("face_shape"), dict) else {}
    shape = str(face.get("id", "oval")) if isinstance(face, dict) else "oval"
    blush = None
    mk = data.get("makeup")
    if isinstance(mk, dict):
        for z in mk.get("shades") or []:
            if isinstance(z, dict) and z.get("id") == "blush" and z.get("colors"):
                c = z["colors"][0]
                blush = c.get("hex") if isinstance(c, dict) else None
    # Мужской уход пока остаётся схемой: цветные зоны ухода на фото выглядели неестественно.
    if data.get("gender") == "male" or not isinstance(mk, dict):
        return None
    return render(image, shape, blush)
