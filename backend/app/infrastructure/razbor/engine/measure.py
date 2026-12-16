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
USE_SCLERA_GAINS = False
LEYE = [33, 160, 158, 133, 153, 144]
REYE = [362, 385, 387, 263, 373, 380]
LIRIS = [468, 469, 470, 471, 472]
RIRIS = [473, 474, 475, 476, 477]
CHEEKS = [205, 425, 50, 280]
FOREHEAD = [151, 9]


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
    for ids in (LIRIS, RIRIS):
        c = P[ids[0]]
        rad = np.mean([np.hypot(*(P[i] - c)) for i in ids[1:]])
        irisr.append(rad)
        iris |= ((xx - c[0]) ** 2 + (yy - c[1]) ** 2) <= (rad * 1.05) ** 2
    scl = eye & ~iris
    px = rgb[scl].astype(np.float32)
    sclera = None
    if len(px) >= 25:
        L = lab(px)[:, 0]
        keep = L >= np.percentile(L, 50)
        px = px[keep]
        # отсеиваем блики (почти белые) и тёмные ресницы
        lin = srgb2lin(px).mean(axis=0)
        sclera = lin
        out["sclera_px"] = int(len(px))
        out["sclera_rgb"] = [int(v) for v in px.mean(axis=0)]
    else:
        out["problems"].append("no_sclera")
    gains = np.ones(3)
    if sclera is not None:
        # белок должен стать нейтральным: приводим к серому той же яркости
        g = sclera.mean() / np.maximum(sclera, 1e-4)
        gains = np.clip(g, 0.6, 1.7)
        out["gains"] = [round(float(x), 2) for x in gains]
        out["cast_ratio_RB"] = round(float(sclera[0] / max(sclera[2], 1e-4)), 2)
    if not USE_SCLERA_GAINS:
        gains = np.ones(3)
    lin_img = srgb2lin(rgb.astype(np.float32)) * gains
    corr = lin2srgb(lin_img).astype(np.uint8)
    # кожа: щёки и лоб внутри маски лица
    skin_m = seg == 3
    pm = np.zeros((h, w), bool)
    rad = int(fw * 0.045)
    for i in CHEEKS + FOREHEAD:
        c = P[i]
        pm |= ((xx - c[0]) ** 2 + (yy - c[1]) ** 2) <= rad**2
    sk = pm & skin_m & ~eye
    if sk.sum() < 200:
        sk = pm
    # исключаем блики и тени по яркости
    S = lab(corr[sk])
    keep = (S[:, 0] > np.percentile(S[:, 0], 15)) & (S[:, 0] < np.percentile(S[:, 0], 92))
    S = S[keep]
    # openCV Lab float: L 0..100, a,b ~ -127..127
    skin = med(S)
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
    # без поправки (для сравнения)
    S0 = lab(rgb[sk])
    out["skin_raw"] = {"L": round(float(np.median(S0[:, 0])), 1), "hue": round(hue(med(S0)), 1)}
    out["ok"] = not out["problems"]
    return out


if __name__ == "__main__":
    import sys, json

    for p in sys.argv[1:]:
        print(p, json.dumps(measure(p), ensure_ascii=False))
