"""Бесплатная замена моделей для разработки: те же шаги, без обращений к RouterAI."""

import io

from PIL import Image

from app.application.razbor.service import Analysis, DrawJob, Drawn

CANNED: dict[str, object] = {
    "gender": "female",
    "summary": "Мягкий и светлый образ",
    "face_shape": {
        "id": "oval",
        "name": "Овал",
        "signs": "Пример для проверки.",
        "note": "",
        "hair_rule": "",
        "clothing_rule": "",
    },
    "color_type": {
        "id": "light_spring",
        "name": "Светлая весна",
        "signs": "Пример для проверки.",
        "metals": "",
        "makeup": "",
        "palette": [{"name_ru": "Персиковый", "hex": "#FFCBA4"}],
        "avoid": [],
        "confidence": 0.5,
        "light_warning": False,
    },
    "haircuts": [
        {"id": "mock_a", "name": "Стрижка А", "reason": "Проверочный текст."},
        {"id": "mock_b", "name": "Стрижка Б", "reason": "Проверочный текст."},
    ],
    "haircuts_avoid": [],
    "beards": [],
    "hair_colors": [
        {"id": "mock_c", "name": "Оттенок", "hex": "#C99A4E", "reason": "Проверочный."}
    ],
    "hair_level": 6,
    "looks": [
        {
            "key": f"studio_{i}",
            "cut": {
                "id": "mock_a",
                "name": "Стрижка А",
                "length": "medium",
                "description": "Проверочный текст.",
                "why": "",
            },
            "shade": {
                "id": "mock_c",
                "name": "Оттенок",
                "hex": "#C99A4E",
                "level": 7,
                "note": "Проверочный.",
            },
            "technique": {"id": "airtouch", "name": "Эйртач", "note": "Проверочный."},
            "outfit": {"style": "top", "hex": "#F1EADF"},
        }
        for i in (1, 2)
    ],
    "clothing": {
        "necklines": ["V-образный"],
        "earrings": ["гвоздики"],
        "glasses": ["тонкая оправа"],
    },
}


def check(data: bytes) -> str | None:
    return None


def analyze(data: bytes) -> Analysis:
    jobs = [DrawJob("studio_1", "a"), DrawJob("studio_2", "b")]
    return Analysis(report=dict(CANNED), jobs=jobs, cost_kopecks=0)


def draw(photo: bytes, prompt: str) -> Drawn:
    out = io.BytesIO()
    Image.new("RGB", (768, 1024), (200, 190, 180)).save(out, "JPEG")
    return Drawn(out.getvalue(), 0)


PREVIEW_CANNED: dict[str, object] = {
    "gender": "female",
    "summary": "Мягкий светлый образ: удлинённое каре с воздушным объёмом у корней и тёплые приглушённые оттенки подчеркнут черты лица.",
    "face_shape": {
        "id": "oval",
        "name": "Овальная",
        "signs": "Сбалансированные пропорции лба, скул и подбородка — подходит большинство длин, особенно мягкие слои у лица.",
        "note": "Избегайте тяжёлой прямой чёлки, которая визуально укорачивает лицо.",
    },
    "color_type": {
        "id": "soft_autumn",
        "name": "Мягкая осень",
        "signs": "Тёплый приглушённый подтон кожи и мягкий контраст внешности. Лучше всего освежают сложные природные оттенки без резкого неона.",
        "palette": [
            {"name_ru": "Тёплый персик", "hex": "#E8B49A"},
            {"name_ru": "Оливковый", "hex": "#7D8B5B"},
            {"name_ru": "Карамель", "hex": "#C58958"},
            {"name_ru": "Пыльная роза", "hex": "#C98D8B"},
            {"name_ru": "Молочный крем", "hex": "#EFE5D5"},
            {"name_ru": "Терракота", "hex": "#B9624B"},
        ],
    },
    "looks": [
        {
            "key": "studio_1",
            "cut": {
                "id": "soft_lob",
                "name": "Удлинённое каре с мягкими слоями",
                "length": "medium",
                "description": "Лёгкая градуировка у лица и мягкий объём у корней открывают скулы и делают образ свежее.",
            },
            "shade": {
                "id": "warm_honey",
                "name": "Тёплый медово-русый",
                "hex": "#B88A58",
                "level": 7,
            },
            "technique": {
                "id": "airtouch",
                "name": "Эйртач",
            },
        }
    ],
}


def preview_analyze(data: bytes) -> Analysis:
    jobs = [DrawJob("studio_1", "mock preview look")]
    return Analysis(report=dict(PREVIEW_CANNED), jobs=jobs, cost_kopecks=0)


def preview_draw(photo: bytes, prompt: str) -> Drawn:
    """Локальная заглушка для 1 образа: аккуратный портретный кадр 3:4 на базе фото, без RouterAI."""
    from PIL import ImageEnhance, ImageOps

    try:
        with Image.open(io.BytesIO(photo)) as src:
            rgb = ImageOps.exif_transpose(src).convert("RGB")
            fitted = ImageOps.fit(rgb, (768, 1024), method=Image.Resampling.LANCZOS)
            fitted = ImageEnhance.Color(fitted).enhance(1.08)
            fitted = ImageEnhance.Contrast(fitted).enhance(1.04)
            out = io.BytesIO()
            fitted.save(out, "JPEG", quality=90)
            return Drawn(out.getvalue(), 0)
    except Exception:
        return draw(photo, prompt)
