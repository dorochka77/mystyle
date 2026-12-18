"""Разбор: замеры кодом -> цветотип правилами -> модель подбирает стрижки/оттенки/одежду -> проверка и повтор."""

import json, base64, re, httpx, numpy as np
import cv2, mediapipe as mp
from . import measure as M
import os as _os

C = (
    _os.path.join(
        _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "assets", "catalog"
    )
    + "/"
)
HC = json.load(open(C + "haircuts.json"))
HCM = json.load(open(C + "haircuts-men.json"))
BEARD = json.load(open(C + "beards-men.json"))
FSM = json.load(open(C + "face-shapes-men.json"))
HCOL = json.load(open(C + "hair-colors.json"))
CT = {t["id"]: t for t in json.load(open(C + "color-types.json"))}
FS = json.load(open(C + "face-shapes.json"))
# прототипы: (тёплый подтон -1..1, глубина 0 светлый..1 тёмный, яркость 0 мягкий..1 яркий)
PROTO = {
    "light_spring": (0.6, 0.15, 0.55),
    "warm_spring": (1, 0.35, 0.7),
    "bright_spring": (0.5, 0.4, 1),
    "light_summer": (-0.6, 0.15, 0.3),
    "cool_summer": (-1, 0.4, 0.4),
    "soft_summer": (-0.3, 0.5, 0.05),
    "soft_autumn": (0.3, 0.5, 0.1),
    "warm_autumn": (1, 0.6, 0.5),
    "deep_autumn": (0.6, 0.9, 0.6),
    "deep_winter": (-0.5, 0.95, 0.7),
    "cool_winter": (-1, 0.7, 0.65),
    "bright_winter": (-0.5, 0.55, 1),
}
W = np.array([2.0, 1.2, 1.2])


def light_check(path, m):
    """Свет по лицу, фон и одежда не участвуют: белок глаза должен быть почти нейтральным, его яркость показывает, хватает ли света."""
    g = m.get("gains") or [1, 1, 1]
    sc = m.get("sclera_rgb")
    # Порог ниже прежнего 1.35: умеренный холодный свет тоже ослабляет доверие к подтону.
    # Поправку пикселей по белкам (USE_SCLERA_GAINS) не включаем: без калибровки она нестабильна.
    cast = 0.0 if max(g) <= 1.2 else (max(g) - 1.2) * 60
    # Предупреждение по прежней шкале 1.35: жёлтая плашка только при сильном оттенке, белок выше 1.55.
    # Цветотип по-прежнему считает cast с 1.2, чтобы умеренный холодный свет ослаблял подтон.
    cast_warn = 0.0 if max(g) <= 1.35 else (max(g) - 1.35) * 60
    bright = float(max(sc)) if sc else None
    return {
        "cast": round(cast, 1),
        "cast_warn": round(cast_warn, 1),
        "sclera_max": bright,
        "too_dark": bool(bright is not None and bright < 100),
        "known": True,
    }


def neutral_copy(path):
    """Копия для модели: фон, одежда и всё, кроме лица и волос, заливается серым и обрезается по голове."""
    bgr = cv2.imread(path)
    h, w = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    seg = (
        M.sg()
        .segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        .category_mask.numpy_view()[:, :, 0]
    )
    seg = cv2.resize(seg.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
    r = M.lm().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    keep = np.isin(seg, [1, 2, 3])
    keep = cv2.dilate(keep.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    out = bgr.copy()
    out[~keep] = (128, 128, 128)
    if r.face_landmarks:
        P = np.array([[p.x * w, p.y * h] for p in r.face_landmarks[0]])
        fw = np.ptp(P[:, 0])
        x0 = int(max(0, P[:, 0].min() - 1.0 * fw))
        x1 = int(min(w, P[:, 0].max() + 1.0 * fw))
        y0 = int(max(0, P[:, 1].min() - 1.0 * fw))
        y1 = int(min(h, P[:, 1].max() + 0.9 * fw))
        out = out[y0:y1, x0:x1]
    p = path + ".neutral.jpg"
    cv2.imwrite(p, out, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return p


def axes(m, cast):
    """Тёплый/холодный, глубина и чистота цвета по замерам кожи, волос и глаз.

    Ось яркости — это чистота, а не один контраст светлой кожи и тёмных волос:
    приглушённая олива с тёмными волосами не должна уходить в яркую зиму.
    Хрому берём по коже и глазам: почти чёрные волосы сами по себе малохроматичны
    и не должны ни гасить настоящую яркую зиму, ни создавать её.
    Подтон по оттенку чуть менее крутой, чем раньше (делитель 8 вместо 6).
    """
    s, e, h = m["skin"], m["eye"], m.get("hair") or m.get("brow") or m["eye"]
    br = m.get("brow")
    if br and m.get("hair"):
        # брови дополняют волосы: окрашивание или шапка меньше сбивают глубину
        V = 0.35 * s["L"] + 0.35 * h["L"] + 0.1 * br["L"] + 0.2 * e["L"]
    else:
        V = 0.35 * s["L"] + 0.45 * h["L"] + 0.2 * e["L"]
    depth = float(np.clip((52 - V) / 24, 0, 1))
    contrast = s["L"] - min(h["L"], e["L"])
    # Волосы участвуют плавно: вес растёт с хромой от 6 до 14. Жёсткий порог «больше 10»
    # давал скачок цветотипа, когда хрома волос гуляла около порога от фото к фото.
    w_hair = float(np.clip((h["chroma"] - 6) / 8, 0, 1))
    meanch = (s["chroma"] + e["chroma"] + w_hair * h["chroma"]) / (2 + w_hair)
    contrast_term = float(np.clip((contrast - 25) / 35, 0, 1))
    chroma_term = float(np.clip((meanch - 8) / 16, 0, 1))
    bright = contrast_term * 0.35 + chroma_term * 0.65
    # Подтон: оттенок кожи плюс жёлтый против красного (b* vs a*).
    # Олива при холодном свете теряет b*, но a* остаётся скромным — не путать с розовым холодом.
    hue_s = float(np.clip((s["hue"] - 55) / 8, -1, 1))
    yb_s = float(np.clip((s["b"] - 0.8 * s["a"]) / 10, -1, 1))
    # у бледной кожи (хрома меньше 14) угол оттенка шумит: пара единиц a/b дают 10 градусов.
    # Тогда опираемся больше на жёлтый против красного, он линейный и не шумит.
    w_h = float(np.clip((s["chroma"] - 4) / 10, 0, 1))
    u_skin = (0.5 * w_h * hue_s + 0.5 * yb_s) / (0.5 * w_h + 0.5)
    u = 0.6 * u_skin + 0.4 * w_hair * float(np.clip((h["hue"] - 60) / 8, -1, 1))
    shrink = 1 - min(1, cast / 25) * 0.8  # при цветном свете подтону верим меньше
    return (
        float(np.clip(u * shrink, -1, 1)),
        depth,
        float(np.clip(bright, 0, 1)),
        {
            "V": round(V, 1),
            "contrast": round(contrast, 1),
            "mean_chroma": round(meanch, 1),
            "contrast_term": round(contrast_term, 2),
            "chroma_term": round(chroma_term, 2),
            "undertone_raw": round(float(u), 2),
            "shrink": round(shrink, 2),
        },
    )


BRIGHT_TYPES = frozenset({"bright_winter", "bright_spring"})
# Ниже этого chroma_term лицо слишком приглушённое, чтобы быть «ярким» типом.
MUTED_CHROMA = 0.35


def classify(m, cast):
    u, d, b, dbg = axes(m, cast)
    v = np.array([u, d, b])
    dist = {k: float(np.sqrt((W * (v - np.array(p)) ** 2).sum())) for k, p in PROTO.items()}
    order = sorted(dist, key=dist.get)
    if order[0] in BRIGHT_TYPES and dbg["chroma_term"] < MUTED_CHROMA:
        rest = [k for k in order if k not in BRIGHT_TYPES]
        if rest:
            order = rest
    best, second = order[0], order[1]
    margin = dist[second] - dist[best]
    conf = float(np.clip(0.45 + margin * 1.2, 0.3, 0.95)) * (1 - min(1, cast / 25) * 0.4)
    return {
        "id": best,
        "second": second,
        "confidence": round(conf, 2),
        "axes": {"warm": round(u, 2), "deep": round(d, 2), "bright": round(b, 2)},
        "debug": dbg,
    }


SYSTEM_RULES = "Тон: подчеркнуть, а не исправить. Никаких оценок внешности вроде «некрасивый», «дефект», «слишком». Не обещай результат. Пиши по-русски, коротко и конкретно, без длинных тире."


def level_from_L(L):
    for lim, lv in (
        (10, 1),
        (18, 2),
        (26, 3),
        (34, 4),
        (42, 5),
        (50, 6),
        (58, 7),
        (66, 8),
        (75, 9),
    ):
        if L < lim:
            return lv
    return 10


MAX_LEVEL_STEP = 3
# с уровня 9 это уже блондинка: светлее родного не предлагаем
BLONDE_LEVEL = 9


def shade_list(ctype, level=None):
    """Оттенки цветотипа не дальше 3 тонов от родного уровня волос в обе стороны: сильнее уже агрессивное осветление или неестественный результат.
    Если таких меньше трёх, добираем ближайшие по уровню. Седину и неон в каталоге не заводим."""
    t = CT[ctype]
    base = [c for c in HCOL if (ctype in c["seasons"] or c["id"] in t["hair_shade_ids"])]
    if not isinstance(level, (int, float)):
        return base
    if level >= BLONDE_LEVEL:
        base = [c for c in base if c["level"] <= level]
    near = [c for c in base if abs(c["level"] - level) <= MAX_LEVEL_STEP]
    if len(near) >= 3:
        return near
    return sorted(base, key=lambda c: abs(c["level"] - level))[: max(3, len(near))]


def fit_level(a, ctype, level):
    """Оттенок вне допустимого диапазона меняем на ближайший к родному уровню из допустимых."""
    hc = a.get("hair_colors") or []
    by = {c["id"]: c for c in HCOL}
    pool = shade_list(ctype, level)
    ok = {c["id"] for c in pool}
    out = []
    for c in hc:
        if c.get("id") in ok and c["id"] not in {x["id"] for x in out}:
            out.append(c)
    for c in sorted(
        pool, key=lambda c: abs(c["level"] - level) if isinstance(level, (int, float)) else 0
    ):
        if len(out) >= min(3, len(hc)):
            break
        if c["id"] not in {x["id"] for x in out}:
            out.append({"id": c["id"], "reason": by[c["id"]]["note"]})
    a["hair_colors"] = out
    return a


def detect_gender(path):
    a, c = call_llm(
        path,
        'Определи по фото пол человека и текущий естественный уровень светлоты волос по шкале 1 чёрный, 2 очень тёмно-коричневый, 3 тёмно-коричневый, 4 каштановый, 5 светло-каштановый, 6 тёмно-русый, 7 русый, 8 светло-русый, 9 очень светлый, 10 платиновый. Верни только JSON {"gender":"male","hair_level":2} или {"gender":"female","hair_level":6}.',
    )
    a = a or {}
    gender = a.get("gender")
    return (gender if gender in ("male", "female") else None), a.get("hair_level"), c


def _lab(hexc):
    r, g, b = [int(hexc[i : i + 2], 16) for i in (1, 3, 5)]
    return cv2.cvtColor(np.uint8([[[b, g, r]]]), cv2.COLOR_BGR2LAB)[0, 0].astype(float) * [
        100 / 255,
        1,
        1,
    ] - [0, 128, 128]


MIN_SHADE_DIST = 14.0


def diversify(a, ctype, level):
    """Три оттенка должны заметно отличаться на глаз (расстояние в Lab не меньше 14), иначе клиент видит три одинаковые картинки.
    Если два слишком похожи, второй из пары заменяем оттенком, который заметно отличается от остальных и ближе всех к родному уровню волос.
    Самый далёкий брать нельзя: так в разбор попадали платина и неестественные цвета."""
    hc = a.get("hair_colors") or []
    by = {c["id"]: c for c in HCOL}
    if len(hc) != 3 or any(c.get("id") not in by for c in hc):
        return a
    lab = {c["id"]: _lab(c["hex"]) for c in HCOL}

    def dist(x, y):
        return float(np.linalg.norm(lab[x] - lab[y]))

    pool = [c["id"] for c in shade_list(ctype, level)]
    lvl = {c["id"]: c["level"] for c in HCOL}

    def closeness(x):
        return abs(lvl[x] - level) if isinstance(level, (int, float)) else 0

    for _ in range(2):
        ids = [c["id"] for c in hc]
        pairs = sorted(((dist(ids[i], ids[j]), i, j) for i in range(3) for j in range(i + 1, 3)))
        d, i, j = pairs[0]
        if d >= MIN_SHADE_DIST:
            break
        keep = [ids[k] for k in range(3) if k != j]
        cand = [x for x in pool if x not in ids]
        if not cand:
            break
        far = [x for x in cand if min(dist(x, k) for k in keep) >= MIN_SHADE_DIST]
        if far:
            best = min(far, key=lambda x: (closeness(x), -min(dist(x, k) for k in keep)))
        else:
            best = max(cand, key=lambda x: min(dist(x, k) for k in keep))
            if min(dist(best, k) for k in keep) <= d:
                break
        hc[j] = {"id": best, "reason": by[best]["note"]}
    a["hair_colors"] = hc
    return a


def ensure_lighter(a, ctype, level):
    """Хотя бы один из трёх оттенков светлее родного на 2-3 тона (если нет, то на 1), если такой есть в наборе.
    Иначе модель уходит в безопасные тёмные тона, а светлее на пару тонов обычно освежает лицо.
    Меняем самый тёмный оттенок на светлый, ближайший к +2, заметно отличный от двух других."""
    hc = a.get("hair_colors") or []
    by = {c["id"]: c for c in HCOL}
    if (
        not isinstance(level, (int, float))
        or len(hc) != 3
        or any(c.get("id") not in by for c in hc)
    ):
        return a
    if level >= BLONDE_LEVEL or any(by[c["id"]]["level"] >= level + 2 for c in hc):
        return a
    ids = [c["id"] for c in hc]
    pool = [c for c in shade_list(ctype, level) if c["id"] not in ids]
    lighter = [c["id"] for c in pool if level + 2 <= c["level"] <= level + MAX_LEVEL_STEP]
    if not lighter:
        if any(by[c["id"]]["level"] > level for c in hc):
            return a
        lighter = [c["id"] for c in pool if level < c["level"] <= level + MAX_LEVEL_STEP]
    if not lighter:
        return a
    j = min(range(3), key=lambda k: by[ids[k]]["level"])
    keep = [ids[k] for k in range(3) if k != j]
    lab = {x: _lab(by[x]["hex"]) for x in lighter + keep}

    def gap(x):
        return min(float(np.linalg.norm(lab[x] - lab[k])) for k in keep)

    best = min(lighter, key=lambda x: (gap(x) < MIN_SHADE_DIST, abs(by[x]["level"] - level - 2)))
    hc[j] = {"id": best, "reason": by[best]["note"]}
    a["hair_colors"] = hc
    return a


def clean(a):
    for k, v in (a.get("clothing") or {}).items():
        a["clothing"][k] = [re.sub(r"\b(\w+)-\1\b", r"\1", x) for x in v]
    return a


KEY = ""


def configure(api_key):
    global KEY
    KEY = api_key


# Подбор стрижек и цветотипа: luna-pro вдвое быстрее qwen и пишет ровнее, около 0,7 ₽ за разбор
# (проба 11.12 на 5 лицах). Пол на загрузке спрашиваем у дешёвой qwen.
ANALYSIS_MODEL = "openai/gpt-5.6-luna-pro"
CHEAP_MODEL = "qwen/qwen3.7-flash"


def call_llm(path, prompt, model=CHEAP_MODEL, temperature=0.2):
    im = cv2.imread(path)
    hh, ww = im.shape[:2]
    k = 1280 / max(hh, ww)
    if k < 1:
        im = cv2.resize(im, (int(ww * k), int(hh * k)), interpolation=cv2.INTER_AREA)
    img = base64.b64encode(
        cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
    ).decode()
    body = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + img}},
                ],
            }
        ],
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }
    cost = 0
    try:
        r = httpx.post(
            "https://routerai.ru/api/v1/chat/completions",
            json=body,
            headers={"Authorization": "Bearer " + KEY},
            timeout=150,
        )
        j = r.json()
        cost = (j.get("usage") or {}).get("cost", 0)
        return json.loads(j["choices"][0]["message"]["content"]), cost
    except Exception:
        return None, cost


_SHAPE_MODEL = None
SHAPE_SURE = 0.7  # ниже этой уверенности отдаём модели две формы на выбор


def _shape_model():
    """Нейросеть формы лица по 478 точкам MediaPipe, обучена на размеченных фото.

    Как обучали и с какой точностью: docs/razbor/face-shape.md.
    """
    global _SHAPE_MODEL
    if _SHAPE_MODEL is None:
        path = _os.path.join(
            _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
            "assets",
            "face_shape_mlp.npz",
        )
        with np.load(path) as m:
            _SHAPE_MODEL = {k: m[k] for k in m.files}
            _SHAPE_MODEL["labels"] = [str(x) for x in m["labels"]]
    return _SHAPE_MODEL


LANDMARK_MIRROR_PERM = (
    0, 1, 2, 248, 4, 5, 6, 249, 8, 9, 10, 11, 12, 13, 14, 15,
    16, 17, 18, 19, 250, 251, 252, 253, 254, 255, 256, 257, 258, 259, 260, 261,
    262, 263, 264, 265, 266, 267, 268, 269, 270, 271, 272, 273, 274, 275, 276, 277,
    278, 279, 280, 281, 282, 283, 284, 285, 286, 287, 288, 289, 290, 291, 292, 293,
    294, 295, 296, 297, 298, 299, 300, 301, 302, 303, 304, 305, 306, 307, 308, 309,
    318, 402, 312, 313, 314, 315, 316, 317, 310, 319, 320, 321, 322, 323, 94, 415,
    325, 326, 327, 328, 329, 330, 331, 332, 333, 334, 335, 336, 337, 338, 339, 340,
    341, 342, 343, 344, 345, 346, 347, 348, 349, 350, 351, 352, 353, 354, 355, 356,
    357, 358, 359, 360, 361, 362, 363, 364, 365, 366, 367, 368, 369, 370, 371, 372,
    373, 374, 375, 376, 377, 378, 379, 151, 152, 380, 381, 382, 383, 384, 385, 386,
    387, 388, 389, 390, 164, 391, 392, 393, 168, 394, 395, 396, 397, 398, 399, 175,
    400, 401, 311, 403, 404, 405, 406, 407, 408, 409, 410, 411, 412, 413, 414, 324,
    416, 417, 418, 195, 419, 197, 420, 199, 200, 421, 422, 423, 424, 425, 426, 427,
    428, 429, 430, 431, 432, 433, 434, 435, 436, 437, 438, 439, 440, 441, 442, 443,
    444, 445, 446, 447, 448, 449, 450, 451, 452, 453, 454, 455, 456, 457, 458, 459,
    460, 461, 462, 463, 464, 465, 466, 467, 3, 7, 20, 21, 22, 23, 24, 25,
    26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41,
    42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57,
    58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73,
    74, 75, 76, 77, 78, 79, 88, 178, 82, 83, 84, 85, 86, 87, 80, 89,
    90, 91, 92, 93, 191, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106,
    107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 121, 122,
    123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138,
    139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150, 153, 154, 155, 156,
    157, 158, 159, 160, 161, 162, 163, 165, 166, 167, 169, 170, 171, 172, 173, 174,
    176, 177, 81, 179, 180, 181, 182, 183, 184, 185, 186, 187, 188, 189, 190, 95,
    192, 193, 194, 196, 198, 201, 202, 203, 204, 205, 206, 207, 208, 209, 210, 211,
    212, 213, 214, 215, 216, 217, 218, 219, 220, 221, 222, 223, 224, 225, 226, 227,
    228, 229, 230, 231, 232, 233, 234, 235, 236, 237, 238, 239, 240, 241, 242, 243,
    244, 245, 246, 247, 473, 476, 475, 474, 477, 468, 471, 470, 469, 472,
)


def mirror_landmarks(P):
    """Горизонтальное отражение 478 точек MediaPipe с перестановкой лево/право."""
    P = np.asarray(P, dtype=float)[:, :2]
    mir = P[list(LANDMARK_MIRROR_PERM)].copy()
    mir[:, 0] = -mir[:, 0]
    return mir


def _shape_probs_once(P, sm):
    P = np.asarray(P, dtype=float)[:, :2]
    le, re_ = P[33], P[263]
    ang = np.arctan2(re_[1] - le[1], re_[0] - le[0])
    c, s = np.cos(-ang), np.sin(-ang)
    Q = (P - P[1]) @ np.array([[c, -s], [s, c]]).T
    Q = Q / np.linalg.norm(Q[234] - Q[454])
    h = np.maximum(Q.ravel() @ sm["W1"] + sm["b1"], 0)
    z = h @ sm["W2"] + sm["b2"]
    e = np.exp(z - z.max())
    return e / e.sum()


def shape_probs(P):
    """Вероятности форм лица, усреднённые по оригиналу и зеркальному отражению.

    Зеркальное фото всегда даёт ту же форму лица и уверенность.
    """
    sm = _shape_model()
    p_orig = _shape_probs_once(P, sm)
    p_mir = _shape_probs_once(mirror_landmarks(P), sm)
    avg = 0.5 * (p_orig + p_mir)
    return dict(zip(sm["labels"], avg.tolist(), strict=True))


def shape_candidates(P):
    """Одна форма при уверенном замере, две самые вероятные при сомнении."""
    pr = sorted(shape_probs(P).items(), key=lambda kv: -kv[1])
    return [pr[0][0]] if pr[0][1] >= SHAPE_SURE else [pr[0][0], pr[1][0]]


def shape_from_landmarks(P):
    return shape_candidates(P)[0]


def face_shape_code(path):
    """Форма лица по контуру из 478 точек MediaPipe: heart, oblong, oval, round или square."""
    bgr = cv2.imread(path)
    h, w = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    r = M.lm().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    P = np.array([[p.x * w, p.y * h] for p in r.face_landmarks[0]])
    d = lambda a, b: float(np.hypot(*(P[a] - P[b])))
    cheek = d(234, 454)
    cands = shape_candidates(P)
    return {
        "id": cands[0],
        "candidates": cands,
        "length_to_cheek": round(d(10, 152) / cheek, 2),
        "jaw_to_cheek": round(d(172, 397) / cheek, 2),
        "forehead_to_cheek": round(d(54, 284) / cheek, 2),
    }


def check(path):
    """Годится ли фото для разбора: причина отказа или None. Результат замеров нужен и следующему шагу."""
    m = M.measure(path)
    if not m.get("ok") and not (m.get("skin") and set(m["problems"]) <= {"no_hair"}):
        return m["problems"][0], m, None
    lc = light_check(path, m)
    # Цветной свет больше не отказ: разбор идёт, в отчёте light_warning.
    if lc.get("too_dark"):
        return "too_dark", m, lc
    return None, m, lc


def _catalogs(gender):
    cuts = HCM if gender == "male" else HC
    shapes = FSM if gender == "male" else FS
    return cuts, shapes


def build_prompt(gender="female", shape_ids=None, types=None, level=None):
    """Кандидатов формы лица и цветотипа считает код по замерам, модель выбирает из них и подбирает стрижки и оттенки."""
    cuts, shapes = _catalogs(gender)
    if shape_ids:
        cuts = [h for h in cuts if set(shape_ids) & set(h["fits_face_shapes"])]
        shapes = [s for s in shapes if s["id"] in shape_ids]
    ctypes = [CT[t] for t in types] if types else list(CT.values())
    cat_h = "\n".join(
        f"{h['id']} | {h['name_ru']} | длина {h['length']} | подходит: {','.join(h['fits_face_shapes'])} | не подходит: {','.join(h['avoid_face_shapes']) or '-'}"
        for h in cuts
    )
    cat_f = "\n".join(f"{s['id']} | {s['name_ru']} | {s['signs']}" for s in shapes)
    cat_t = "\n".join(
        f"{t['id']} | {t['name_ru']} | подтон {t['undertone']} | {t['lightness']} светлота | контраст {t['contrast']} | {t['signs']}"
        for t in ctypes
    )
    allowed = {c["id"] for t in (types or list(CT)) for c in shade_list(t, level)}
    shades = [c for c in HCOL if c["id"] in allowed]
    cat_c = "\n".join(
        f"{c['id']} | {c['name_ru']} | уровень {c['level']} | цветотипы: {','.join(c['seasons'])}"
        for c in shades
    )
    who = "Клиент мужчина. " if gender == "male" else ""
    if gender == "male":
        cat_b = "\n".join(
            f"{b['id']} | {b['name_ru']} | густота: {b['needs_density']} | подходит: {','.join(b['fits_face_shapes'])} | не подходит: {','.join(b['avoid_face_shapes']) or '-'}"
            for b in BEARD
        )
        extra_cat = (
            f"\nБОРОДЫ И УСЫ (id | название | нужная густота | подходит | не подходит):\n{cat_b}\n"
        )
        extra_json = '"beards":[{"id":"...","reason":"до 160 знаков"}],'
        wear = '"clothing":{"necklines":["...","..."],"glasses":["...","..."],"accessories":["...","..."]}'
        rules = "haircuts ровно 3, если beards пустой, то 4. beards: от 0 до 2 из списка, ТОЛЬКО если на фото явно видна борода, усы или густая щетина, и она подходит форме лица, иначе пустой массив."
        keys = ("necklines", "glasses", "accessories")
    else:
        extra_cat = ""
        extra_json = (
            '"haircuts_avoid":[{"id":"...","reason":"мягко, почему стоит попробовать осторожно"}],'
        )
        wear = '"clothing":{"necklines":["...","..."],"earrings":["...","..."],"glasses":["...","..."]}'
        rules = (
            "haircuts 4 (меньше только по правилу длины ниже). haircuts_avoid от 2 до 3, только такие, где форма лица в «не подходит» (для овала допустим пустой массив). "
            "hair_length_now это длина волос сейчас по фото: short (выше подбородка), medium (от подбородка до плеч), long (ниже плеч). "
            "Стрижки длиннее, чем сейчас, не предлагай: отрезать легко, отращивать годами. Длина any считается как medium. "
            "При short только short, при medium только short и medium, при long любые. Если подходящих по форме лица и длине меньше 4, верни сколько есть. "
            "При medium и long минимум 2 из 4 стрижек той же длины, что сейчас."
        )
        keys = ("necklines", "earrings", "glasses")
    del keys
    return f"""Ты стилист. {who}Форму лица выбери по фото только из списка ниже (кандидатов один или два, их дал замер по точкам лица). Цветотип выбери по фото только из списка ниже (кандидатов один или два, их дал замер цвета). Остальные рекомендации бери ТОЛЬКО из каталогов ниже и только натуральные оттенки волос. {SYSTEM_RULES}

ФОРМЫ ЛИЦА:
{cat_f}

ЦВЕТОТИПЫ:
{cat_t}

СТРИЖКИ И ПРИЧЁСКИ (id | название | длина | подходит формам | не подходит формам):
{cat_h}
{extra_cat}
ОТТЕНКИ ВОЛОС (id | название | уровень светлоты, 1 чёрный, 10 платина | для каких цветотипов):
{cat_c}

Верни ТОЛЬКО JSON без пояснений в таком виде:
{{"face_shape":{{"id":"...","confidence":0.0,"note":"до 160 знаков"}},
"color_type":{{"id":"...","confidence":0.0,"note":"до 160 знаков"}},
"hair_level_now":1,
"hair_length_now":"short",
"haircuts":[{{"id":"...","reason":"до 160 знаков"}}],
{extra_json}
"hair_colors":[{{"id":"...","reason":"до 160 знаков"}}],
{wear},
"summary":"образ в трёх словах, до 60 знаков"}}
Правила: {rules} У каждой стрижки форма лица есть в «подходит». hair_level_now это текущий уровень светлоты волос по фото, число от 1 до 10. hair_colors ровно 3 из оттенков, где указан выбранный цветотип. Оттенки в списке уже подобраны под родной цвет волос клиента, не дальше 3 тонов светлее или темнее: выбирай те, что лучше сочетаются с цветотипом, кожей и глазами. Один из трёх обязательно на 2 тона светлее родного, если такой есть в списке: светлый оттенок освежает лицо. Не бери все три темнее родного. Исключение: если родной уровень 9 или 10, это блондинка, светлее родного не предлагай. clothing: в каждом из списков ровно 2 или 3 непустых пункта, это обязательно. Все id только из каталогов."""


# Длина стрижки по шагам. any (пучок, полураспущенные) требует хотя бы средней длины.
LENGTH_RANK = {"short": 0, "medium": 1, "any": 1, "long": 2}


def length_errors(now, picked):
    """Не длиннее, чем человек носит сейчас: отрезать легко, отращивать годами.

    При средних и длинных минимум две стрижки той же длины, что сейчас.
    """
    if now not in ("short", "medium", "long"):
        return ["hair_length_now"]
    rank = LENGTH_RANK[now]
    ranks = [LENGTH_RANK.get(h["length"], 1) for h in picked]
    if any(r > rank for r in ranks):
        return ["haircuts_length"]
    if now != "short" and sum(1 for r in ranks if r == rank) < 2:
        return ["haircuts_length"]
    return []


def cuts_needed(gender, now, catalog, shape, beards):
    """Сколько стрижек ждём: 4 (мужчине с бородой 3), но не больше, чем есть под форму лица и длину."""
    if gender == "male":
        return 3 if beards else 4
    if now not in LENGTH_RANK or now == "any":
        return 4
    fit = [
        h
        for h in catalog
        if shape in h["fits_face_shapes"] and LENGTH_RANK.get(h["length"], 1) <= LENGTH_RANK[now]
    ]
    return max(1, min(4, len(fit)))


def validate(a, gender="female", shape_ids=None, types=None):
    """Проверка ответа модели: id из каталогов, числа и совместимость. Пустой список значит ответ годится."""
    cuts, shapes = _catalogs(gender)
    errs = []
    hid = {h["id"]: h for h in cuts}
    cid = {c["id"]: c for c in HCOL}
    shape = (a.get("face_shape") or {}).get("id")
    ctype = (a.get("color_type") or {}).get("id")
    if shape not in {s["id"] for s in shapes} or (shape_ids and shape not in shape_ids):
        errs.append("face_shape")
    if ctype not in CT or (types and ctype not in types):
        errs.append("color_type")
    be = a.get("beards") or []
    if gender == "male":
        bid = {b["id"] for b in BEARD}
        if len(be) > 2 or any(b.get("id") not in bid for b in be):
            errs.append("beards")
    hs = a.get("haircuts") or []
    need = cuts_needed(gender, a.get("hair_length_now"), cuts, shape, be)
    if (
        len(hs) != need
        or any(h.get("id") not in hid for h in hs)
        or len({h["id"] for h in hs}) != need
    ):
        errs.append("haircuts")
    elif shape in {s["id"] for s in shapes} and any(
        shape not in hid[h["id"]]["fits_face_shapes"] for h in hs
    ):
        errs.append("haircuts_fit")
    elif gender == "female":
        errs += length_errors(a.get("hair_length_now"), [hid[h["id"]] for h in hs])
    hc = a.get("hair_colors") or []
    if len(hc) != 3 or any(c.get("id") not in cid for c in hc):
        errs.append("hair_colors")
    else:
        if ctype in CT and any(
            ctype not in cid[c["id"]]["seasons"] and c["id"] not in CT[ctype]["hair_shade_ids"]
            for c in hc
        ):
            errs.append("hair_colors_type")
    cl = a.get("clothing") or {}
    keys = (
        ("necklines", "glasses", "accessories")
        if gender == "male"
        else ("necklines", "earrings", "glasses")
    )
    for k in keys:
        v = [x for x in (cl.get(k) or []) if isinstance(x, str) and x.strip()]
        if not 2 <= len(v) <= 3:
            errs.append("clothing_" + k)
    if not a.get("summary"):
        errs.append("summary")
    return errs


def _tidy_avoid(a, gender):
    """Лучше не делать: оставляем только настоящие стрижки, у которых форма лица в «не подходит»."""
    if gender == "male":
        return
    hid = {h["id"]: h for h in HC}
    shape = a["face_shape"]["id"]
    a["haircuts_avoid"] = [
        h
        for h in (a.get("haircuts_avoid") or [])
        if h.get("id") in hid and shape in hid[h["id"]]["avoid_face_shapes"]
    ][:3]


def measured_shape(path):
    """Кандидаты формы лица по замеру точек (одна или две); None, если замер не удался."""
    try:
        return face_shape_code(path)["candidates"]
    except Exception:
        return None


# больше этой доли пересвеченной кожи: замер кожи ненадёжен, уверенность режем
SKIN_CLIPPED_MAX = 0.2


def effective_cast(m, lc):
    """Цветной свет, который остался после поправки по белкам.

    Если поправка по белку прошла (белок найден и свет не экзотический), оттенок света
    уже убран из пикселей, и подтону верим полностью. Иначе как раньше: чем цветнее свет,
    тем ближе подтон к нейтральному.
    """
    wb = m.get("wb") or {}
    if wb.get("applied") and wb.get("reliable"):
        return 0.0
    return float(lc.get("cast", 0.0))


def color_type_of(m, lc):
    """Итоговый цветотип считают правила по нормализованным замерам, модель его не выбирает.

    Возвращает id, ближайший запасной тип, уверенность и флаг reliable (была ли надёжная
    поправка света по белкам). Одежда и фон сюда не попадают: замер идёт по маскам лица,
    волос, бровей и глаз.
    """
    if not m.get("skin") or not m.get("eye"):
        return None
    c = classify(m, effective_cast(m, lc))
    wb = m.get("wb") or {}
    c["reliable"] = bool(
        wb.get("applied")
        and wb.get("reliable")
        and float(m.get("skin_clipped") or 0) <= SKIN_CLIPPED_MAX
    )
    if not c["reliable"]:
        c["confidence"] = round(min(c["confidence"], 0.6), 2)
    return c


def analyze(path, m, lc, gender="female"):
    """Форму лица и кандидатов цветотипа считает код, модель выбирает цветотип из них и подбирает стрижки и оттенки.

    Пол проверен один раз на загрузке (мужское фото не принимаем), здесь его не спрашиваем заново.
    """
    res = {"measure": m, "light_warning": lc.get("cast_warn", 0) > 12}
    res["gender"] = gender
    shape_ids = measured_shape(path)
    verdict = color_type_of(m, lc)
    # цветотип решают правила, модели даём ровно один: так одежда на фото и случайность
    # модели не могут его поменять
    types = [verdict["id"]] if verdict else None
    res["shape_measured"] = shape_ids
    res["types_measured"] = types
    res["color_measured"] = verdict
    if verdict and verdict["reliable"]:
        # свет уже выровнен по белкам, жёлтое предупреждение не нужно
        res["light_warning"] = False
    hm = m.get("hair")
    level = level_from_L(hm["L"]) if hm else None
    prompt = build_prompt(gender, shape_ids, types, level)
    total = 0.0
    a = None
    for _attempt in range(3):
        a, c = call_llm(path, prompt, ANALYSIS_MODEL, temperature=0)
        total += c
        if a is None:
            continue
        if verdict and isinstance(a.get("color_type"), dict):
            a["color_type"]["id"] = verdict["id"]
        if level is not None:
            a["hair_level_now"] = level
        errs = validate(a, gender, shape_ids, types)
        if not errs:
            break
        prompt += (
            "\n\nПредыдущий ответ не прошёл проверку: "
            + ", ".join(errs)
            + ". Исправь строго по правилам."
        )
    if a is None or validate(a, gender, shape_ids, types):
        return None, total
    ctype = a["color_type"]["id"]
    if verdict:
        res["color_type"] = {
            "id": ctype,
            "confidence": verdict["confidence"],
            "second": verdict["second"],
            "reliable": verdict["reliable"],
        }
    else:
        conf = a["color_type"].get("confidence")
        res["color_type"] = {
            "id": ctype,
            "confidence": conf if isinstance(conf, (int, float)) else 0.5,
        }
    level = a.get("hair_level_now")
    res["hair_level"] = level
    res["hair_length_now"] = a.get("hair_length_now")
    _tidy_avoid(a, gender)
    res["analysis"] = clean(
        ensure_lighter(diversify(fit_level(a, ctype, level), ctype, level), ctype, level)
    )
    return res, total
