"""Замеры и подбор на MediaPipe/OpenCV и модели RouterAI. Тяжёлые библиотеки грузим лениво:
процесс API их не импортирует, только воркер, и только когда пришёл разбор."""

import hashlib
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.application.razbor.service import Analysis, DrawJob
from app.infrastructure.razbor import studio, techniques

# Длинная сторона снимка для всех расчётов. Полноразмерное фото съедает до 2,3 ГБ памяти,
# при 1280 пикселях пик около 500 МБ, а цвет кожи и форма лица те же.
MAX_SIDE = 1280
ASSETS = Path(__file__).parent / "assets" / "catalog"


def _pipeline() -> Any:
    from app.infrastructure.razbor.engine import pipeline

    module: Any = pipeline
    return module


def _catalog(name: str) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads((ASSETS / name).read_text(encoding="utf-8"))
    return data


def _catalog_obj(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ASSETS / name).read_text(encoding="utf-8"))
    return data


def _shrink(data: bytes) -> bytes:
    import cv2
    import numpy as np

    im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise ValueError("bad_image")
    k = MAX_SIDE / max(im.shape[:2])
    if k < 1:
        im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("bad_image")
    return bytes(buf.tobytes())


# Порог мелкого лица из 65b280a: лицо уже 170 px или меньше 13% ширины кадра.
FACE_MIN_PX = 170
FACE_MIN_FRAC = 0.13


def upload_face_refusal(data: bytes) -> str | None:
    """Простая проверка на загрузке: есть ли лицо и не мелкое ли оно.

    Только детектор точек лица. Сегментация, резкость, свет и пол не проверяются.
    Размеры снимка проверяет нормализация файла до этого шага.
    """
    import cv2
    import mediapipe as mp
    import numpy as np

    from app.infrastructure.razbor.engine import measure as M

    bgr = cv2.imdecode(np.frombuffer(_shrink(data), np.uint8), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("bad_image")
    _h, w = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    found = M.lm().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    faces = found.face_landmarks or []
    if not faces:
        return "no_face"
    if len(faces) > 1:
        return "many_faces"
    fw = float(np.ptp(np.array([p.x * w for p in faces[0]])))
    # Порог в пикселях задан для кадра, уменьшенного до MAX_SIDE, как и в замерах разбора.
    if fw < FACE_MIN_PX or fw / w < FACE_MIN_FRAC:
        return "face_small"
    return None


@dataclass
class _Checked:
    reason: str | None
    measure: dict[str, Any]
    light: dict[str, Any] | None


class RazborEngine:
    """Один снимок за раз: результат проверки хранится для шага анализа."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._last: tuple[str, _Checked] | None = None

    def _checked(self, data: bytes) -> tuple[Path, _Checked, tempfile.TemporaryDirectory[str]]:
        pipeline = _pipeline()
        pipeline.configure(self._api_key)
        tmp = tempfile.TemporaryDirectory(prefix="razbor-")
        path = Path(tmp.name) / "photo.jpg"
        path.write_bytes(_shrink(data))
        digest = hashlib.sha256(data).hexdigest()
        if self._last is not None and self._last[0] == digest:
            return path, self._last[1], tmp
        reason, measure, light = pipeline.check(str(path))
        checked = _Checked(reason, measure, light)
        self._last = (digest, checked)
        return path, checked, tmp

    def check(self, data: bytes) -> str | None:
        _, checked, tmp = self._checked(data)
        tmp.cleanup()
        return checked.reason

    def male_refusal(self, data: bytes) -> str | None:
        """Пол той же нейронкой, что и разбор. Мужское фото на загрузке не принимаем."""
        pipeline = _pipeline()
        pipeline.configure(self._api_key)
        tmp = tempfile.TemporaryDirectory(prefix="razbor-gender-")
        try:
            path = Path(tmp.name) / "photo.jpg"
            path.write_bytes(_shrink(data))
            gender, _level, _cost = pipeline.detect_gender(str(path))
        finally:
            tmp.cleanup()
        if gender is None:
            return "gender_unknown"
        if gender == "male":
            return "male_photo"
        return None

    def analyze(self, data: bytes) -> Analysis:
        pipeline = _pipeline()
        path, checked, tmp = self._checked(data)
        try:
            # Фото проверено один раз при загрузке. Здесь замеры нужны только анализу,
            # отказ по резкости, свету или волосам разбор после оплаты не останавливает.
            light = checked.light
            if light is None:
                light = pipeline.light_check(str(path), checked.measure)
            res, cost = pipeline.analyze(str(path), checked.measure, light)
        finally:
            tmp.cleanup()
        if res is None:
            raise RuntimeError("analysis_failed")
        return build_analysis(res, round(cost * 100))


def build_analysis(res: dict[str, Any], cost_kopecks: int) -> Analysis:
    """Склеивает ответ модели с каталогами: на страницу уходят готовые названия, цвета и тексты."""
    a = res["analysis"]
    male = res.get("gender") == "male"
    cuts = {c["id"]: c for c in _catalog("haircuts.json") + _catalog("haircuts-men.json")}
    beards = {c["id"]: c for c in _catalog("beards-men.json")}
    colors = {c["id"]: c for c in _catalog("hair-colors.json")}
    types = {c["id"]: c for c in _catalog("color-types.json")}
    shapes = {c["id"]: c for c in _catalog("face-shapes-men.json" if male else "face-shapes.json")}
    ctype = types[res["color_type"]["id"]]
    shape = shapes[a["face_shape"]["id"]]
    haircuts = [
        {"id": h["id"], "name": cuts[h["id"]]["name_ru"], "reason": h["reason"]}
        for h in a["haircuts"]
    ]
    beard_list = [
        {"id": b["id"], "name": beards[b["id"]]["name_ru"], "reason": b.get("reason", "")}
        for b in (a.get("beards") or [])
        if b.get("id") in beards
    ]
    picked = [colors[c["id"]] for c in a["hair_colors"]]
    techs: list[dict[str, Any] | None] = (
        [None] * len(picked) if male else list(techniques.pick(picked))
    )
    shades = [
        {
            "id": c["id"],
            "name": colors[c["id"]]["name_ru"],
            "hex": colors[c["id"]]["hex"],
            "reason": c["reason"],
            **(
                {"technique": {"id": t["id"], "name": t["name_ru"], "note": t["note"]}} if t else {}
            ),
        }
        for c, t in zip(a["hair_colors"], techs, strict=True)
    ]
    avoid = [
        {"id": h["id"], "name": cuts[h["id"]]["name_ru"], "reason": h.get("reason", "")}
        for h in (a.get("haircuts_avoid") or [])
        if h.get("id") in cuts
    ]
    report: dict[str, object] = {
        "gender": "male" if male else "female",
        "summary": a["summary"],
        "face_shape": {
            "id": shape["id"],
            "name": shape["name_ru"],
            "signs": shape["signs"],
            "note": a["face_shape"].get("note", ""),
            "hair_rule": shape.get("hair_rule", ""),
            "clothing_rule": shape.get("clothing_rule", ""),
        },
        "color_type": {
            "id": ctype["id"],
            "name": ctype["name_ru"],
            "signs": ctype["signs"],
            "metals": ctype.get("metals", ""),
            "makeup": ctype.get("makeup", ""),
            "palette": ctype["palette"],
            "avoid": ctype.get("avoid", []),
            "confidence": res["color_type"]["confidence"],
            "light_warning": res.get("light_warning", False),
            # для разбора жалоб: ближайший тип, оси замера и была ли надёжная поправка света
            "second": res["color_type"].get("second"),
            "reliable": res["color_type"].get("reliable"),
            "axes": (res.get("color_measured") or {}).get("axes"),
        },
        "haircuts": haircuts,
        "haircuts_avoid": avoid,
        "beards": beard_list,
        "hair_colors": shades,
        "hair_level": res.get("hair_level"),
        "hair_length_now": res.get("hair_length_now"),
        "clothing": a["clothing"],
    }
    model_cuts = [cuts[h["id"]] for h in a["haircuts"]]
    shape_id = str(a["face_shape"].get("id", ""))
    if male:
        men = _catalog("haircuts-men.json")
        model_cuts = studio.mix_men_cuts(model_cuts, men, shape_id)
    else:
        model_cuts = studio.mix_women_cuts(
            model_cuts,
            _catalog("haircuts.json"),
            shape_id,
            res.get("hair_length_now"),
            {str(h["id"]) for h in avoid},
        )
    looks = _studio_looks(res, ctype, picked, model_cuts, male=male)
    report["looks"] = looks
    jobs = [DrawJob(lk["key"], studio.prompt(lk)) for lk in looks]
    return Analysis(report=report, jobs=jobs, cost_kopecks=cost_kopecks)


def _studio_looks(
    res: dict[str, Any],
    ctype: dict[str, Any],
    picked: list[dict[str, Any]],
    cuts: list[dict[str, Any]],
    male: bool = False,
) -> list[dict[str, Any]]:
    """Восемь образов: три оттенка от модели, остальные из списка подходящих по уровню."""
    level = res.get("hair_level")
    rest: list[dict[str, Any]] = []
    if isinstance(level, int):
        listed = _pipeline().shade_list(ctype["id"], level)
        have = {c["id"] for c in picked}
        rest = [c for c in sorted(listed, key=lambda c: -c["level"]) if c["id"] not in have]
    return studio.looks(picked + rest, cuts, outfit_colors(ctype), male=male)


def outfit_colors(ctype: dict[str, Any]) -> list[dict[str, Any]]:
    """Восемь цветов одежды для образов, только из палитры цветотипа.

    Сначала база и акценты, выбранные вручную в outfits.json (вперемешку, чтобы образы
    различались), потом остальная палитра. Цветов из «не идут» тут не бывает.
    """
    pal = [p for p in ctype.get("palette", []) if isinstance(p, dict) and p.get("hex")]
    by_name = {p["name_ru"]: p for p in pal}
    plan = _catalog_obj("outfits.json").get(str(ctype.get("id")), {})
    base = [by_name[n] for n in plan.get("base", []) if n in by_name]
    accents = [by_name[n] for n in plan.get("accents", []) if n in by_name]
    mixed: list[dict[str, Any]] = []
    for i in range(max(len(base), len(accents))):
        mixed += base[i : i + 1] + accents[i : i + 1]
    out = mixed + [p for p in pal if p not in mixed]
    return out[: studio.LOOKS] or [{"name_ru": "Молочный", "hex": "#F4EFE6"}]


def _who(male: bool) -> str:
    return "man" if male else "woman"


def _keep(male: bool) -> str:
    return (
        f"Edit this photo. Keep the same {_who(male)}: identical face, facial features, skin, "
        "expression, pose, clothing, lighting, background and objects. Change only what is "
        "described. Realistic natural result, natural hairline, no wig look, no filters, "
        "photorealistic, same framing."
    )


def _words(slug: str) -> str:
    return slug.removeprefix("m_").replace("_", " ")


def cut_prompt(cut: dict[str, Any], male: bool) -> str:
    return (
        f"{_keep(male)} Hairstyle: {_words(cut['id'])}, {cut['length']} length. "
        f"{cut['description']} Keep the current hair colour unchanged."
    )


def beard_prompt(beard: dict[str, Any]) -> str:
    return (
        f"{_keep(True)} Facial hair: {_words(beard['id'].removeprefix('b_'))}. "
        f"{beard['description']} Keep the hairstyle and hair colour unchanged."
    )


def look_key(cut_id: str, color_id: str) -> str:
    """Картинка «стрижка в оттенке»: каждая стрижка в каждом рекомендованном оттенке."""
    return f"look_{cut_id}__{color_id}"


def _tech(tech: dict[str, Any] | None) -> str:
    """Модная техника поверх оттенка: светлота и подтон задаёт оттенок, техника только игру."""
    if not tech:
        return ""
    return (
        f" Colouring technique: {tech['prompt']}. The base shade stays {{base}}, salon quality, "
        "expensive looking, realistic."
    )


def look_prompt(
    cut: dict[str, Any], color: dict[str, Any], male: bool, tech: dict[str, Any] | None = None
) -> str:
    return (
        f"{_keep(male)} Hairstyle: {_words(cut['id'])}, {cut['length']} length. "
        f"{cut['description']} Hair colour: {_words(color['id'])} ({color['hex']}), "
        "clearly visible but natural looking, not saturated, with slightly darker roots "
        "blended in." + _tech(tech).replace("{base}", color["hex"])
    )


def recolor_prompt(color: dict[str, Any], male: bool, tech: dict[str, Any] | None = None) -> str:
    """Для дешёвой модели: та же картинка, меняется только цвет волос."""
    hexv = color["hex"]
    return (
        f"Edit this photo. Keep the same {_who(male)}: identical face, facial features, skin, "
        "expression, pose, clothing, lighting, background and the exact same hairstyle, "
        f"haircut shape and length. Change only the hair colour to {_words(color['id'])} "
        f"({hexv}). Match this shade: keep it exactly as light or as dark as {hexv}, "
        "dark brown shades stay brown, not black. Clearly visible but natural looking, "
        "not saturated, with slightly darker roots blended in."
        + _tech(tech).replace("{base}", hexv)
        + " Photorealistic, same framing."
    )


def color_prompt(color: dict[str, Any], male: bool) -> str:
    return (
        f"{_keep(male)} Hair: keep the current hairstyle and length unchanged, change only the "
        f"colour to {_words(color['id'])} ({color['hex']}), natural looking, not saturated, "
        "with slightly darker roots blended in."
    )


def _shade_out(s: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": s["id"],
        "name": s["name_ru"],
        "hex": s["hex"],
        "level": int(s["level"]),
        "note": s.get("note", ""),
    }


def pick_color_shades(report: dict[str, Any], look_key: str, n: int) -> list[dict[str, Any]]:
    """Доплата «Образ в других цветах»: n других оттенков цветотипа для стрижки образа.

    Сначала оттенки, которых нет ни в одном образе разбора, потом уже показанные в других
    образах; свой оттенок образа не повторяем. Ближе к родному уровню волос идут первыми.
    Техника остаётся та же, если подходит оттенку, иначе подбирается по каталогу.
    """
    looks = [lk for lk in report.get("looks") or [] if isinstance(lk, dict)]
    base = next((lk for lk in looks if lk.get("key") == look_key), None)
    ctype = (report.get("color_type") or {}).get("id")
    if base is None or not ctype:
        return []
    own = base["shade"]["id"]
    used = {lk["shade"]["id"] for lk in looks}
    level = report.get("hair_level")
    native = level if isinstance(level, int) else int(base["shade"]["level"])
    near = _pipeline().shade_list(ctype, level if isinstance(level, int) else None)
    wide = _pipeline().shade_list(ctype)

    def rank(c: dict[str, Any]) -> tuple[int, int, str]:
        return (abs(int(c["level"]) - native), -int(c["level"]), c["id"])

    picked: list[dict[str, Any]] = []
    for pool in (near, wide):
        for fresh in (True, False):
            for c in sorted(pool, key=rank):
                if len(picked) >= n:
                    break
                if c["id"] == own or any(p["id"] == c["id"] for p in picked):
                    continue
                if (c["id"] not in used) == fresh:
                    picked.append(c)
    tech_id = base["technique"]["id"]
    out = []
    for c in picked:
        tech = techniques.BY_ID.get(tech_id)
        if tech is None or not techniques._fits(tech, c):
            tech = techniques.pick([c])[0]
        out.append(
            {
                "shade": _shade_out(c),
                "technique": {"id": tech["id"], "name": tech["name_ru"], "note": tech["note"]},
            }
        )
    return out


_RANK = {"short": 0, "medium": 1, "long": 2}


def new_look(report: dict[str, Any], variant: str) -> dict[str, Any] | None:
    """Перегенерация: новый образ на месте старого, с другой стрижкой и другим оттенком.

    Стрижка берётся из каталога под форму лица и не длиннее волос сейчас: по
    report["hair_length_now"], а в старых отчётах без него не длиннее самой длинной
    стрижки разбора (их уже подбирали по длине). Сначала стрижки, которых нет ни в одном
    образе, ближе по длине к прежней; потом уже показанные. Оттенок выбирается как в
    доплате «в других цветах»: сначала не показанный, ближе к родному уровню. Одежда та же.
    """
    looks = [lk for lk in report.get("looks") or [] if isinstance(lk, dict)]
    base = next((lk for lk in looks if lk.get("key") == variant), None)
    if base is None:
        return None
    male = base.get("gender") == "male"
    now = report.get("hair_length_now")
    if now in _RANK:
        limit = _RANK[str(now)]
    else:
        limit = max(_RANK.get(str(lk["cut"].get("length")), 1) for lk in looks)
    shape = str((report.get("face_shape") or {}).get("id", ""))
    avoid = {h.get("id") for h in report.get("haircuts_avoid") or [] if isinstance(h, dict)}
    # Что уже было на месте этого образа, чтобы следующая попытка не вернула прежний вариант.
    seen: dict[str, Any] = base["seen"] if isinstance(base.get("seen"), dict) else {}
    seen_cuts = [*seen.get("cuts", []), base["cut"]["id"]]
    seen_shades = [*seen.get("shades", []), base["shade"]["id"]]
    used = {lk["cut"]["id"] for lk in looks} | set(seen_cuts)
    own_rank = _RANK.get(str(base["cut"].get("length")), 1)
    cuts = [
        c
        for c in _catalog("haircuts-men.json" if male else "haircuts.json")
        if c.get("length") in _RANK
        and _RANK[c["length"]] <= limit
        and shape in (c.get("fits_face_shapes") or [])
        and shape not in (c.get("avoid_face_shapes") or [])
        and c["id"] not in avoid
        and c["id"] != base["cut"]["id"]
    ]
    if not cuts:
        return None
    cut = min(cuts, key=lambda c: (c["id"] in used, abs(_RANK[c["length"]] - own_rank)))
    shades = pick_color_shades(report, variant, 12)
    shades = [x for x in shades if x["shade"]["id"] not in seen_shades] or shades
    look = {
        **base,
        "seen": {"cuts": seen_cuts, "shades": seen_shades},
        "cut": {
            "id": cut["id"],
            "name": cut["name_ru"],
            "length": cut["length"],
            "description": cut["description"],
            "why": cut.get("why", ""),
        },
    }
    if shades:
        look["shade"], look["technique"] = shades[0]["shade"], shades[0]["technique"]
    return look


def colors_prompts(look: dict[str, Any]) -> tuple[str, str]:
    """Перекраска готовой картинки образа и запасной запрос полной отрисовки."""
    male = look.get("gender") == "male"
    tech_id = look["technique"]["id"]
    tech = {"prompt": studio.STRONG.get(tech_id, tech_id)}
    return recolor_prompt(look["shade"], male, tech), studio.prompt(look)
