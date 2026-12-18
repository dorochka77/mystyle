"""Измерение цвета лица кодом: кожа, волосы, радужка, поправка на свет по белкам глаз."""

import numpy as np, cv2, mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision
import os
import functools

D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


@functools.cache
def lm():
    """Модели грузим один раз на процесс и только когда они понадобились: API их не трогает."""
    return vision.FaceLandmarker.create_from_options(
        vision.FaceLandmarkerOptions(
            base_options=mpt.BaseOptions(model_asset_path=D + "/face_landmarker.task"), num_faces=3
        )
    )


@functools.cache
def sg():
    return vision.ImageSegmenter.create_from_options(
        vision.ImageSegmenterOptions(
            base_options=mpt.BaseOptions(model_asset_path=D + "/seg.tflite"),
            output_category_mask=True,
        )
    )


SHARP_MIN = 15
# Опорный белый: белок глаза приводим к типичному цвету белка (чуть тёплый, не чисто серый)
# и к типичной яркости. Это убирает оттенок света и экспозицию: кожа, волосы и глаза
# мерятся относительно белка того же человека, а он от фото к фото один и тот же.
# Цель (R/G 1.17, B/G 0.93 в линейном RGB) взята между типичным цветом белка из литературы
# и средним по сгенерированным лицам, на которых настраивались пороги.
SCLERA_TARGET = np.array([1.17, 1.0, 0.93])
SCLERA_TARGET_G = 0.38  # линейная яркость белка после поправки, около 165 в sRGB
GAIN_MIN, GAIN_MAX = 0.45, 2.4
# если белок дальше этого от типичного по цвету, свет экзотический: поправка частичная
SCLERA_RATIO_OK = (0.45, 2.2)
SHADOW_DL = 8.0
SKIN_R = 0.06  # радиус участка кожи в долях ширины лица
LBROW = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
RBROW = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
SKIN_POINTS = [205, 425, 50, 280, 187, 411, 151, 9, 108, 337, 199]
LEYE = [33, 160, 158, 133, 153, 144]
REYE = [362, 385, 387, 263, 373, 380]
LIRIS = [468, 469, 470, 471, 472]
RIRIS = [473, 474, 475, 476, 477]


def srgb2lin(x):
    x = x / 255.0
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin2srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055) * 255


def lab(rgb):  # rgb uint8 Nx3 -> Lab (D65), используем OpenCV float
    a = np.asarray(rgb, np.float32).reshape(-1, 1, 3) / 255.0
    return cv2.cvtColor(a, cv2.COLOR_RGB2LAB).reshape(-1, 3)


def med(a):
    return np.median(a, axis=0)


def sclera_ref(rgb, eyes):
    """Опорный белый по белкам обоих глаз.

    Пиксели белка: самые богатые синим внутри контура глаза без радужки (кожа века и ресницы
    бедны синим). Порядок пикселей по одному каналу не меняется от оттенка света и экспозиции,
    поэтому при любом свете берутся одни и те же пиксели. Пересвеченные (блик) не берём.
    Цвет белка считаем медианой отношений R/G и B/G по пикселям обоих глаз (от яркости
    не зависят), яркость по более светлому глазу: при боковом свете второй в тени.
    """
    ratios, greens, rgbs = [], [], []
    for m in eyes:
        px = rgb[m]
        if len(px) < 30:
            continue
        px = px[px.max(axis=1) < 250]
        if len(px) < 20:
            continue
        blue = px[:, 2].astype(np.float32)
        sel = px[blue >= np.percentile(blue, 60)]
        if len(sel) < 12:
            continue
        lin = srgb2lin(sel.astype(np.float32))
        g = np.maximum(lin[:, 1], 1e-4)
        ratios.append(np.stack([lin[:, 0] / g, lin[:, 2] / g], axis=1))
        greens.append(float(np.median(lin[:, 1])))
        rgbs.append(sel)
    if not ratios:
        return None
    rr = np.median(np.concatenate(ratios), axis=0)
    G = max(greens)
    allpx = np.concatenate(rgbs)
    return {
        "lin": np.array([rr[0] * G, G, rr[1] * G]),
        "px": int(len(allpx)),
        "rgb": [int(v) for v in allpx.mean(axis=0)],
    }


def white_balance(sclera):
    """Множители по каналам в линейном RGB, чтобы белок стал типичным белком типичной яркости.

    Без белка поправки нет (reliable False): тогда цветотип по-старому меньше верит подтону.
    При очень цветном свете поправка только наполовину, и тоже reliable False.
    """
    if sclera is None or sclera[1] < 0.02:
        return {"gains": np.ones(3), "applied": False, "reliable": False, "exposure": 1.0}
    ratio = sclera / max(float(sclera[1]), 1e-4)
    chroma = SCLERA_TARGET / np.maximum(ratio, 1e-4)
    lo, hi = SCLERA_RATIO_OK
    reliable = bool(np.all(ratio >= lo) and np.all(ratio <= hi))
    if not reliable:
        chroma = np.sqrt(chroma)
    expo = float(np.clip(SCLERA_TARGET_G / float(sclera[1]), GAIN_MIN, GAIN_MAX))
    g = np.clip(chroma * expo, GAIN_MIN, GAIN_MAX)
    return {
        "gains": g,
        "applied": True,
        "reliable": reliable,
        "exposure": round(expo, 2),
        "chroma_gains": [round(float(x), 2) for x in chroma],
    }



YAW_WARN = 0.28  # порог поворота головы: асимметрия расстояния нос–скулы > 28%


def measure_yaw(P):
    """Оценка поворота головы (yaw) по асимметрии расстояния от кончика носа до скул.

    Возвращает долю в [0, 1]: 0 — строго анфас, > YAW_WARN — заметный поворот в сторону.
    """
    P = np.asarray(P, dtype=float)[:, :2]
    le, re_ = P[33], P[263]
    ang = np.arctan2(re_[1] - le[1], re_[0] - le[0])
    c, s = np.cos(-ang), np.sin(-ang)
    Q = (P - P[1]) @ np.array([[c, -s], [s, c]]).T
    d_left = abs(float(Q[234, 0]))
    d_right = abs(float(Q[454, 0]))
    denom = d_left + d_right
    if denom < 1e-6:
        return 0.0
    return round(abs(d_left - d_right) / denom, 3)

def measure(path):
    bgr = cv2.imread(path)
    h, w = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    out = {"ok": False, "problems": []}
    r = lm().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    if not r.face_landmarks:
        out["problems"].append("no_face")
        return out
    if len(r.face_landmarks) > 1:
        out["problems"].append("many_faces")
        return out
    P = np.array([[p.x * w, p.y * h] for p in r.face_landmarks[0]])
    fw = np.ptp(P[:, 0])
    fh = np.ptp(P[:, 1])
    out["face_w_px"] = int(fw)
    out["face_w_frac"] = round(fw / w, 3)
    yaw = measure_yaw(P)
    out["yaw"] = yaw
    out["yaw_warning"] = yaw > YAW_WARN
    if fw < 170 or fw / w < 0.13:
        out["problems"].append("face_small")
    crop = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)[
        max(0, int(P[:, 1].min())) : int(P[:, 1].max()),
        max(0, int(P[:, 0].min())) : int(P[:, 0].max()),
    ]
    crop = cv2.resize(
        crop,
        (400, max(1, int(400 * crop.shape[0] / max(1, crop.shape[1])))),
        interpolation=cv2.INTER_AREA,
    )
    sharp = cv2.Laplacian(crop, cv2.CV_64F).var()
    out["sharpness"] = round(float(sharp), 1)
    if sharp < SHARP_MIN:
        out["problems"].append("blur")
    seg = (
        sg()
        .segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        .category_mask.numpy_view()[:, :, 0]
    )
    if seg.shape != (h, w):
        seg = cv2.resize(seg.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)

    def poly(idx):
        m = np.zeros((h, w), np.uint8)
        cv2.fillPoly(m, [P[idx].astype(np.int32)], 1)
        return m.astype(bool)

    # белок глаза: внутри контура глаза, без радужки, светлые малонасыщенные пиксели
    eye = poly(LEYE) | poly(REYE)
    yy, xx = np.mgrid[:h, :w]
    iris = np.zeros((h, w), bool)
    irisr = []
    eyes = []
    for ids, lid in ((LIRIS, LEYE), (RIRIS, REYE)):
        c = P[ids[0]]
        rad = np.mean([np.hypot(*(P[i] - c)) for i in ids[1:]])
        irisr.append(rad)
        disk = ((xx - c[0]) ** 2 + (yy - c[1]) ** 2) <= (rad * 1.05) ** 2
        iris |= disk
        wide = ((xx - c[0]) ** 2 + (yy - c[1]) ** 2) <= (rad * 1.15) ** 2
        eyes.append(poly(lid) & ~wide)
    ref = sclera_ref(rgb, eyes)
    sclera = None
    if ref is not None:
        sclera = ref["lin"]
        out["sclera_px"] = ref["px"]
        out["sclera_rgb"] = ref["rgb"]
    else:
        out["problems"].append("no_sclera")
    if sclera is not None:
        # прежняя шкала цветного света: насколько белок далёк от серого (её читает light_check)
        g = sclera.mean() / np.maximum(sclera, 1e-4)
        out["gains"] = [round(float(x), 2) for x in np.clip(g, 0.6, 1.7)]
        out["cast_ratio_RB"] = round(float(sclera[0] / max(sclera[2], 1e-4)), 2)
    wb = white_balance(sclera)
    out["wb"] = {k: v for k, v in wb.items() if k != "gains"}
    lin_img = srgb2lin(rgb.astype(np.float32)) * wb["gains"].astype(np.float32)
    corr = lin2srgb(lin_img).astype(np.uint8)
    del lin_img
    # кожа: щёки, лоб и подбородок внутри маски лица, по каждому участку отдельно.
    # Участки в тени (боковой свет) отбрасываем, блики и тени внутри участка срезаем перцентилями.
    skin_m = seg == 3
    # пересвеченные пиксели (любой канал у потолка) цвет кожи уже не несут
    unclipped = rgb.max(axis=2) < 250
    rad = int(fw * SKIN_R)
    patches = []
    n_all = n_clip = 0
    for i in SKIN_POINTS:
        c = P[i]
        pm = (((xx - c[0]) ** 2 + (yy - c[1]) ** 2) <= rad**2) & ~eye
        n_all += int(pm.sum())
        n_clip += int((pm & ~unclipped).sum())
        m_ = pm & skin_m & unclipped
        if m_.sum() < 40:
            m_ = pm & unclipped
        if m_.sum() < 20:
            continue
        S = lab(corr[m_])
        keep = (S[:, 0] > np.percentile(S[:, 0], 15)) & (S[:, 0] < np.percentile(S[:, 0], 92))
        if keep.sum() < 10:
            continue
        patches.append(med(S[keep]))
    if not patches:
        out["problems"].append("no_skin")
        return out
    Pt = np.array(patches)
    # вес участка плавно падает, если он темнее светлых участков (тень от бокового света);
    # плавный вес, а не отбор по порогу: иначе цвет кожи скачет, когда участок то входит, то нет
    wt = np.clip(1 - (np.percentile(Pt[:, 0], 75) - Pt[:, 0]) / SHADOW_DL, 0.05, 1)
    skin = (Pt * wt[:, None]).sum(axis=0) / wt.sum()
    out["skin_patches"] = int((wt > 0.5).sum())
    # доля пересвеченной кожи: при большой цвет кожи читается по остаткам, верим меньше
    out["skin_clipped"] = round(n_clip / max(1, n_all), 3)
    # брови: тёмные пиксели внутри контура брови, дополняют волосы (окрашивание, шапка)
    bm = poly(LBROW) | poly(RBROW)
    brow = None
    if bm.sum() >= 60:
        B = lab(corr[bm])
        dark = B[:, 0] <= np.percentile(B[:, 0], 40)
        if dark.sum() >= 20:
            brow = med(B[dark])
    # волосы
    hm = seg == 1
    box = np.zeros((h, w), bool)
    x0, x1 = int(P[:, 0].min() - 0.25 * fw), int(P[:, 0].max() + 0.25 * fw)
    y0, y1 = int(P[:, 1].min() - 0.6 * fw), int(P[:, 1].min() + 0.12 * fw)
    box[max(0, y0) : max(0, y1), max(0, x0) : max(0, x1)] = True
    hm = hm & box
    if hm.sum() < 300:
        out["problems"].append("no_hair")
        hair = None
    else:
        Hh = lab(corr[hm])
        keep = (Hh[:, 0] > np.percentile(Hh[:, 0], 8)) & (Hh[:, 0] < np.percentile(Hh[:, 0], 92))
        hair = med(Hh[keep])
        # медиана тянет в тени между прядями, глаз видит цвет по светлой части волос
        hair[0] = float(np.percentile(Hh[keep][:, 0], 70))
        hair[0] = max(hair[0], 8.0)
    # радужка
    ir = iris & ~poly(LEYE + REYE) if False else iris
    I = lab(corr[iris])
    keep = (I[:, 0] > np.percentile(I[:, 0], 25)) & (I[:, 0] < np.percentile(I[:, 0], 90))
    eyec = med(I[keep]) if keep.sum() > 5 else med(I)

    def hue(v):
        return float(np.degrees(np.arctan2(v[2], v[1])))

    def ch(v):
        return float(np.hypot(v[1], v[2]))

    out["skin"] = {
        "L": round(float(skin[0]), 1),
        "a": round(float(skin[1]), 1),
        "b": round(float(skin[2]), 1),
        "hue": round(hue(skin), 1),
        "chroma": round(ch(skin), 1),
    }
    out["eye"] = {
        "L": round(float(eyec[0]), 1),
        "hue": round(hue(eyec), 1),
        "chroma": round(ch(eyec), 1),
    }
    if hair is not None:
        out["hair"] = {
            "L": round(float(hair[0]), 1),
            "hue": round(hue(hair), 1),
            "chroma": round(ch(hair), 1),
        }
    if brow is not None:
        out["brow"] = {
            "L": round(float(brow[0]), 1),
            "hue": round(hue(brow), 1),
            "chroma": round(ch(brow), 1),
        }
    # без поправки (для сравнения)
    S0 = lab(rgb[skin_m & ~eye]) if (skin_m & ~eye).sum() >= 50 else lab(rgb[eye])
    out["skin_raw"] = {"L": round(float(np.median(S0[:, 0])), 1), "hue": round(hue(med(S0)), 1)}
    out["ok"] = not out["problems"]
    return out


if __name__ == "__main__":
    import sys, json

    for p in sys.argv[1:]:
        print(p, json.dumps(measure(p), ensure_ascii=False))
