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
    "clothing": {
        "necklines": ["V-образный"],
        "earrings": ["гвоздики"],
        "glasses": ["тонкая оправа"],
    },
}


def check(data: bytes) -> str | None:
    return None


def analyze(data: bytes) -> Analysis:
    jobs = [
        DrawJob("cut_mock_a", "a"),
        DrawJob("cut_mock_b", "b"),
        DrawJob("look_mock_a__mock_c", "ac", base="cut_mock_a"),
        DrawJob("look_mock_b__mock_c", "bc", base="cut_mock_b"),
    ]
    return Analysis(report=dict(CANNED), jobs=jobs, cost_kopecks=0)


def draw(photo: bytes, prompt: str) -> Drawn:
    out = io.BytesIO()
    Image.new("RGB", (768, 1024), (200, 190, 180)).save(out, "JPEG")
    return Drawn(out.getvalue(), 0)
