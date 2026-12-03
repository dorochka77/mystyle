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
    cast = 0.0 if max(g) <= 1.35 else (max(g) - 1.35) * 60
    bright = float(max(sc)) if sc else None
    return {
        "cast": round(cast, 1),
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
    s, e, h = m["skin"], m["eye"], m.get("hair") or m["eye"]
    V = 0.35 * s["L"] + 0.45 * h["L"] + 0.2 * e["L"]
    depth = float(np.clip((52 - V) / 24, 0, 1))
    contrast = s["L"] - min(h["L"], e["L"])
    meanch = (s["chroma"] + e["chroma"] + h["chroma"]) / 3
    bright = float(
        np.clip((contrast - 25) / 35, 0, 1) * 0.7 + np.clip((meanch - 8) / 16, 0, 1) * 0.3
    )
    u = 0.6 * np.clip((s["hue"] - 55) / 6, -1, 1) + 0.4 * (
        np.clip((h["hue"] - 60) / 6, -1, 1) if h["chroma"] > 10 else 0
    )
    shrink = 1 - min(1, cast / 25) * 0.8  # при цветном свете подтону верим меньше
    return (
        float(np.clip(u * shrink, -1, 1)),
        depth,
        bright,
        {
            "V": round(V, 1),
            "contrast": round(contrast, 1),
            "mean_chroma": round(meanch, 1),
            "undertone_raw": round(float(u), 2),
            "shrink": round(shrink, 2),
        },
    )


def classify(m, cast):
    u, d, b, dbg = axes(m, cast)
    v = np.array([u, d, b])
    dist = {k: float(np.sqrt((W * (v - np.array(p)) ** 2).sum())) for k, p in PROTO.items()}
    order = sorted(dist, key=dist.get)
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


def shade_list(ctype, level):
    """Оттенки не светлее текущих волос больше чем на 1 уровень, темнее можно до 2 уровней. Смелые цвета не предлагаем."""
    t = CT[ctype]
    base = [c for c in HCOL if (ctype in c["seasons"] or c["id"] in t["hair_shade_ids"])]
    nat = [c for c in base if c["boldness"] != "смело"] or base
    if isinstance(level, (int, float)):
        for up, down in ((1, 1), (1, 2), (1, 3), (2, 4)):
            near = [c for c in nat if -down <= c["level"] - level <= up]
            if len(near) >= 3:
                return near
        # у светлого типа нет оттенков рядом с тёмными волосами: берём оттенки соседних типов того же времени года
        fam = ctype.split("_")[-1]
        ext = [
            c
            for c in HCOL
            if c["boldness"] != "смело" and any(x.endswith("_" + fam) for x in c["seasons"])
        ]
        for up, down in ((1, 1), (1, 2), (1, 3)):
            near = [c for c in ext if -down <= c["level"] - level <= up]
            if len(near) >= 3:
                return near
    return nat


def shortlist(cuts, shape, k=4):
    """Стрижки для формы лица выбирает код, а не модель: одно и то же фото всегда даёт один и тот же набор.
    Берём подходящие форме и не противопоказанные, самые универсальные, по одной на длину (средняя, длинная, короткая), затем следующие по универсальности и простоте укладки."""
    fit = [
        h
        for h in cuts
        if shape in h["fits_face_shapes"]
        and shape not in h["avoid_face_shapes"]
        and h["length"] != "any"
    ]
    rank = sorted(
        fit,
        key=lambda h: (
            -len(h["fits_face_shapes"]) + len(h["avoid_face_shapes"]),
            h["effort"],
            not h["ok_for_thin_hair"],
            h["id"],
        ),
    )
    out = []
    for length in ("medium", "long", "short"):
        for h in rank:
            if h["length"] == length and h not in out:
                out.append(h)
                break
    for h in rank:
        if len(out) >= k:
            break
        if h not in out:
            out.append(h)
    return out[:k] or cuts[:k]


def build_prompt(ctype, measures, gender="female", level=None, shape=None):
    if gender == "male":
        return build_prompt_m(ctype, level, shape)
    cat_h = "\n".join(
        f"{h['id']} | {h['name_ru']} | длина {h['length']} | подходит: {','.join(h['fits_face_shapes'])} | не подходит: {','.join(h['avoid_face_shapes']) or '-'}"
        for h in (shortlist(HC, shape) if shape else HC)
    )
    cat_f = "\n".join(f"{s['id']} | {s['name_ru']} | {s['signs']}" for s in FS)
    t = CT[ctype]
    allowed = shade_list(ctype, level)
    cat_c = "\n".join(
        f"{c['id']} | {c['name_ru']} | {c['hex']} | уровень {c['level']}" for c in allowed
    )
    return f"""Ты стилист. Цветотип клиентки уже определён измерениями: {t["name_ru"]} ({t["signs"]}). Не меняй его. По фото определи только форму лица и подбери рекомендации ТОЛЬКО из каталогов. {SYSTEM_RULES}

ФОРМЫ ЛИЦА:
{cat_f}

СТРИЖКИ (id | название | длина | подходит | не подходит):
{cat_h}

ОТТЕНКИ ВОЛОС (id | название | hex | уровень светлоты, 1 чёрный, 10 платина):
{cat_c}

Верни ТОЛЬКО JSON:
{{"face_shape":{{"id":"...","confidence":0.0,"note":"до 160 знаков"}},
"hair_level_now":1,
"haircuts":[{{"id":"...","reason":"до 160 знаков"}}],
"haircuts_avoid":[{{"id":"...","reason":"мягко, почему стоит попробовать осторожно"}}],
"hair_colors":[{{"id":"...","reason":"до 160 знаков"}}],
"clothing":{{"necklines":["...","..."],"earrings":["...","..."],"glasses":["...","..."]}},
"summary":"образ в трёх словах, до 60 знаков"}}
Правила: haircuts ровно 4, у каждой форма лица есть в «подходит». haircuts_avoid от 2 до 3 из тех, где форма лица в «не подходит» (для овала допустимо пустой массив). hair_level_now это текущий уровень светлоты волос по фото, число от 1 до 10. hair_colors ровно 3 из списка выше, уровень светлоты не дальше 1 от hair_level_now, если таких нет, то не дальше 2. Три оттенка должны заметно отличаться друг от друга по тону (например тёплый, нейтральный, холодный) или по светлоте, а не быть тремя близкими золотистыми. clothing: в каждом из трёх списков ровно 2 или 3 непустых пункта, это обязательно. Все id только из каталогов."""


def build_prompt_m(ctype, level=None, shape=None):
    cat_h = "\n".join(
        f"{h['id']} | {h['name_ru']} | длина {h['length']} | подходит: {','.join(h['fits_face_shapes'])} | не подходит: {','.join(h['avoid_face_shapes']) or '-'}"
        for h in (shortlist(HCM, shape) if shape else HCM)
    )
    cat_b = "\n".join(
        f"{b['id']} | {b['name_ru']} | густота: {b['needs_density']} | подходит: {','.join(b['fits_face_shapes'])} | не подходит: {','.join(b['avoid_face_shapes']) or '-'}"
        for b in BEARD
    )
    cat_f = "\n".join(f"{s['id']} | {s['name_ru']} | {s['signs']}" for s in FSM)
    t = CT[ctype]
    allowed = shade_list(ctype, level)
    cat_c = "\n".join(
        f"{c['id']} | {c['name_ru']} | {c['hex']} | уровень {c['level']}" for c in allowed
    )
    return f"""Ты стилист. Клиент мужчина. Цветотип уже определён измерениями: {t["name_ru"]} ({t["signs"]}). Не меняй его. По фото определи форму лица и подбери рекомендации ТОЛЬКО из каталогов. {SYSTEM_RULES}

ФОРМЫ ЛИЦА:
{cat_f}

СТРИЖКИ (id | название | длина | подходит | не подходит):
{cat_h}

БОРОДЫ И УСЫ (id | название | нужная густота | подходит | не подходит):
{cat_b}

ОТТЕНКИ ВОЛОС (id | название | hex | уровень светлоты, 1 чёрный, 10 платина):
{cat_c}

Верни ТОЛЬКО JSON:
{{"face_shape":{{"id":"...","confidence":0.0,"note":"до 160 знаков"}},
"hair_level_now":1,
"haircuts":[{{"id":"...","reason":"до 160 знаков"}}],
"beards":[{{"id":"...","reason":"до 160 знаков"}}],
"hair_colors":[{{"id":"...","reason":"до 160 знаков"}}],
"clothing":{{"necklines":["...","..."],"glasses":["...","..."],"accessories":["...","..."]}},
"summary":"образ в трёх словах, до 60 знаков"}}
Правила: haircuts ровно 3, если beards пустой, то 4. У каждой стрижки форма лица есть в «подходит». hair_level_now это текущий уровень светлоты волос по фото, число от 1 до 10. beards: от 0 до 2 из списка, ТОЛЬКО если на фото явно видна борода, усы или густая щетина, и она подходит форме лица. Если лицо гладко выбрито или растительности почти не видно, beards пустой массив. hair_colors ровно 3, уровень светлоты не дальше 1 от hair_level_now, если таких нет, то не дальше 2. clothing: в каждом из трёх списков ровно 2 или 3 непустых пункта, это обязательно. Все id только из каталогов."""


def validate_m(a):
    errs = []
    hid = {h["id"]: h for h in HCM}
    bid = {b["id"] for b in BEARD}
    cid = {c["id"]: c for c in HCOL}
    if a.get("face_shape", {}).get("id") not in {s["id"] for s in FSM}:
        errs.append("face_shape")
    be = a.get("beards") or []
    if len(be) > 2 or any(b.get("id") not in bid for b in be):
        errs.append("beards")
    hs = a.get("haircuts") or []
    if len(hs) != (3 if be else 4) or any(h.get("id") not in hid for h in hs):
        errs.append("haircuts")
    elif any(a["face_shape"]["id"] not in hid[h["id"]]["fits_face_shapes"] for h in hs):
        errs.append("haircuts_fit")
    hc = a.get("hair_colors") or []
    lv = a.get("hair_level_now")
    if len(hc) != 3 or any(c.get("id") not in cid for c in hc):
        errs.append("hair_colors")
    elif isinstance(lv, (int, float)) and any(abs(cid[c["id"]]["level"] - lv) > 2 for c in hc):
        errs.append("hair_colors_level")
    cl = a.get("clothing") or {}
    for k in ("necklines", "glasses", "accessories"):
        v = [x for x in (cl.get(k) or []) if isinstance(x, str) and x.strip()]
        if not 2 <= len(v) <= 3:
            errs.append("clothing_" + k)
    if not a.get("summary"):
        errs.append("summary")
    return errs


def detect_gender(path):
    a, c = call_llm(
        path,
        'Определи по фото пол человека и текущий естественный уровень светлоты волос по шкале 1 чёрный, 2 очень тёмно-коричневый, 3 тёмно-коричневый, 4 каштановый, 5 светло-каштановый, 6 тёмно-русый, 7 русый, 8 светло-русый, 9 очень светлый, 10 платиновый. Верни только JSON {"gender":"male","hair_level":2} или {"gender":"female","hair_level":6}.',
    )
    a = a or {}
    return a.get("gender", "female"), a.get("hair_level"), c


def validate(a, ctype, gender="female"):
    if gender == "male":
        return validate_m(a)
    errs = []
    hid = {h["id"]: h for h in HC}
    cid = {c["id"] for c in HCOL}
    if a.get("face_shape", {}).get("id") not in {s["id"] for s in FS}:
        errs.append("face_shape")
    hs = a.get("haircuts") or []
    if len(hs) != 4 or any(h.get("id") not in hid for h in hs):
        errs.append("haircuts")
    elif a["face_shape"]["id"] not in [] and any(
        a["face_shape"]["id"] not in hid[h["id"]]["fits_face_shapes"] for h in hs
    ):
        errs.append("haircuts_fit")
    hc = a.get("hair_colors") or []
    lvl = {c["id"]: c["level"] for c in HCOL}
    lv = a.get("hair_level_now")
    if len(hc) != 3 or any(c.get("id") not in cid for c in hc):
        errs.append("hair_colors")
    elif isinstance(lv, (int, float)) and any(abs(lvl[c["id"]] - lv) > 2 for c in hc):
        errs.append("hair_colors_level")
    elif not isinstance(lv, (int, float)):
        errs.append("hair_level_now")
    cl = a.get("clothing") or {}
    for k in ("necklines", "earrings", "glasses"):
        v = [x for x in (cl.get(k) or []) if isinstance(x, str) and x.strip()]
        if not 2 <= len(v) <= 3:
            errs.append("clothing_" + k)
    if not a.get("summary"):
        errs.append("summary")
    return errs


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
    Если два слишком похожи, второй из пары заменяем самым далёким от остальных оттенком из допустимых для цветотипа и уровня волос."""
    hc = a.get("hair_colors") or []
    by = {c["id"]: c for c in HCOL}
    if len(hc) != 3 or any(c.get("id") not in by for c in hc):
        return a
    lab = {c["id"]: _lab(c["hex"]) for c in HCOL}

    def dist(x, y):
        return float(np.linalg.norm(lab[x] - lab[y]))

    pool = [
        c["id"]
        for c in shade_list(ctype, level)
        if not isinstance(level, (int, float)) or abs(c["level"] - level) <= 2
    ]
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
        best = max(cand, key=lambda x: min(dist(x, k) for k in keep))
        if min(dist(best, k) for k in keep) <= d:
            break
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


def call_llm(path, prompt):
    im = cv2.imread(path)
    hh, ww = im.shape[:2]
    k = 1280 / max(hh, ww)
    if k < 1:
        im = cv2.resize(im, (int(ww * k), int(hh * k)), interpolation=cv2.INTER_AREA)
    img = base64.b64encode(
        cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
    ).decode()
    body = {
        "model": "qwen/qwen3.7-flash",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + img}},
                ],
            }
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    r = httpx.post(
        "https://routerai.ru/api/v1/chat/completions",
        json=body,
        headers={"Authorization": "Bearer " + KEY},
        timeout=150,
    )
    j = r.json()
    cost = (j.get("usage") or {}).get("cost", 0)
    try:
        return json.loads(j["choices"][0]["message"]["content"]), cost
    except Exception:
        return None, cost


def face_shape_code(path):
    """Форма лица по пропорциям 478 точек: длина/скулы, челюсть/скулы, лоб/скулы. Пороги пока не откалиброваны."""
    bgr = cv2.imread(path)
    h, w = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    r = M.lm().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    P = np.array([[p.x * w, p.y * h] for p in r.face_landmarks[0]])
    d = lambda a, b: float(np.hypot(*(P[a] - P[b])))
    cheek = d(234, 454)
    LW = d(10, 152) / cheek
    jaw = d(172, 397) / cheek
    fore = d(54, 284) / cheek
    chin = d(149, 378) / cheek
    if jaw < 0.74 and fore < 0.84:
        sid = "diamond"
    elif fore >= 0.93 and jaw < 0.76:
        sid = "heart"
    elif LW >= 1.38:
        sid = "oblong"
    elif jaw >= 0.84 and LW < 1.38:
        sid = "square"
    elif LW < 1.18 and chin >= 0.42:
        sid = "round"
    else:
        sid = "oval"
    return {
        "id": sid,
        "length_to_cheek": round(LW, 2),
        "jaw_to_cheek": round(jaw, 2),
        "forehead_to_cheek": round(fore, 2),
    }


def check(path):
    """Годится ли фото для разбора: причина отказа или None. Результат замеров нужен и следующему шагу."""
    m = M.measure(path)
    if not m.get("ok") and not (m.get("skin") and set(m["problems"]) <= {"no_hair"}):
        return m["problems"][0], m, None
    lc = light_check(path, m)
    if lc["cast"] > 12:
        return "colored_light", m, lc
    if lc.get("too_dark"):
        return "too_dark", m, lc
    return None, m, lc


def analyze(path, m, lc):
    """Цветотип и форма лица кодом, подбор и тексты моделью. Возвращает отчёт и стоимость в рублях."""
    res = {"measure": m}
    cl = classify(m, lc["cast"])
    res["color_type"] = cl
    res["light_warning"] = lc["cast"] > 12
    npath = neutral_copy(path)
    gender, lvl, gc = detect_gender(npath)
    res["gender"] = gender
    res["hair_level_llm"] = lvl
    hl = (m.get("hair") or {}).get("L")
    if hl is not None and not isinstance(lvl, (int, float)):
        lvl = level_from_L(hl)
    res["hair_level"] = lvl
    fsc = face_shape_code(path)
    res["face_shape_code"] = fsc
    prompt = (
        build_prompt(cl["id"], m, gender, lvl, fsc["id"])
        + f"\n\nФорма лица уже определена замерами по точкам лица: {fsc['id']}. Укажи face_shape.id строго {fsc['id']} и выбери стрижки из списка выше."
    )
    total = gc
    a = None
    for attempt in range(3):
        a, c = call_llm(npath, prompt)
        total += c
        if a is None:
            continue
        if isinstance(a.get("face_shape"), dict):
            a["face_shape"]["id"] = fsc["id"]
        errs = validate(a, cl["id"], gender)
        if not errs:
            break
        prompt += (
            "\n\nПредыдущий ответ не прошёл проверку: "
            + ", ".join(errs)
            + ". Исправь строго по правилам."
        )
    if a is None or validate(a, cl["id"], gender):
        return None, total
    res["analysis"] = clean(diversify(a, cl["id"], lvl))
    return res, total
