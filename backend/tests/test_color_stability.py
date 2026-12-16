"""Цветотип не должен зависеть от оттенка света, экспозиции, одежды и фона.

Фото в fixtures/generated-face.jpg сгенерировано, реального человека на нём нет.
"""

from pathlib import Path

import numpy as np
import pytest

from app.infrastructure.razbor.engine import measure as M
from app.infrastructure.razbor.engine import pipeline as p

FACE = Path(__file__).parent / "fixtures" / "generated-face.jpg"


def _eye_pixels(gains: tuple[float, float, float]) -> np.ndarray:
    """Белок (светлый, богатый синим) и кожа века (бедная синим) в одном «глазу»."""
    rng = np.random.default_rng(1)
    sclera = np.array([0.42, 0.37, 0.34]) * (1 + 0.02 * rng.standard_normal((300, 3)))
    lid = np.array([0.40, 0.25, 0.18]) * (1 + 0.02 * rng.standard_normal((200, 3)))
    lin = np.concatenate([sclera, lid]) * np.array(gains)
    return M.lin2srgb(lin).astype(np.uint8)


def _ref(gains: tuple[float, float, float]) -> dict:
    px = _eye_pixels(gains)
    img = px.reshape(1, -1, 3)
    mask = np.ones(img.shape[:2], bool)
    ref = M.sclera_ref(img, [mask])
    assert ref is not None
    return ref


@pytest.mark.parametrize(
    "gains", [(1.2, 1.0, 0.78), (0.85, 1.0, 1.25), (0.6, 0.6, 0.6), (1.4, 1.4, 1.4)]
)
def test_поправка_по_белку_убирает_оттенок_света_и_экспозицию(gains) -> None:
    base = M.white_balance(_ref((1.0, 1.0, 1.0))["lin"])
    lit = M.white_balance(_ref(gains)["lin"])
    assert base["reliable"]
    assert lit["reliable"]
    # кожа под этим светом после поправки та же, что без него
    skin = np.array([0.30, 0.20, 0.15])
    a = skin * base["gains"]
    b = skin * np.array(gains) * lit["gains"]
    assert np.allclose(a, b, rtol=0.04)


def test_без_белка_поправки_нет_и_тип_менее_уверенный() -> None:
    wb = M.white_balance(None)
    assert wb["applied"] is False
    assert wb["reliable"] is False
    assert np.allclose(wb["gains"], 1)
    m = {
        "skin": {"L": 70, "a": 14, "b": 22, "hue": 57.5, "chroma": 26.1},
        "eye": {"L": 40, "a": 8, "b": 14, "hue": 60.3, "chroma": 16.1},
        "hair": {"L": 40, "a": 10, "b": 18, "hue": 60.9, "chroma": 20.6},
        "wb": {k: v for k, v in wb.items() if k != "gains"},
    }
    c = p.color_type_of(m, {"cast": 0.0})
    assert c is not None
    assert c["reliable"] is False
    assert c["confidence"] <= 0.6


def test_экзотический_свет_даёт_частичную_поправку() -> None:
    wb = M.white_balance(np.array([0.5, 0.2, 0.05]))
    assert wb["applied"] is True
    assert wb["reliable"] is False


def test_модель_не_меняет_цветотип_правил(monkeypatch) -> None:
    """Модели уходит один цветотип; даже если она вернёт другой, в отчёте тип правил."""
    seen = {}

    def fake_llm(path, prompt, model=None, temperature=0.2):
        seen["temperature"] = temperature
        seen["prompt"] = prompt
        return {
            "face_shape": {"id": "oval"},
            "color_type": {"id": "deep_winter", "confidence": 0.9},
            "haircuts": [],
            "hair_colors": [],
            "clothing": {},
        }, 0.0

    monkeypatch.setattr(p, "call_llm", fake_llm)
    monkeypatch.setattr(p, "measured_shape", lambda path: ["oval"])
    monkeypatch.setattr(p, "validate", lambda *a, **k: [])
    m = {
        "skin": {"L": 72, "a": 13, "b": 24, "hue": 61.6, "chroma": 27.3},
        "eye": {"L": 42, "a": 8, "b": 15, "hue": 61.9, "chroma": 17.0},
        "hair": {"L": 55, "a": 12, "b": 20, "hue": 59.0, "chroma": 23.3},
        "wb": {"applied": True, "reliable": True},
    }
    verdict = p.color_type_of(m, {"cast": 0.0})
    res, _ = p.analyze("unused.jpg", m, {"cast": 0.0, "cast_warn": 0.0})
    assert res is not None
    assert res["color_type"]["id"] == verdict["id"] != "deep_winter"
    assert res["types_measured"] == [verdict["id"]]
    assert seen["temperature"] == 0


# ---- на сгенерированном лице: нужен MediaPipe и модели из assets ----

cv2 = pytest.importorskip("cv2")
pytest.importorskip("mediapipe")


def _variant(tmp_path: Path, name: str, fn) -> str:
    rgb = cv2.cvtColor(cv2.imread(str(FACE)), cv2.COLOR_BGR2RGB)
    out = fn(rgb)
    path = tmp_path / f"{name}.jpg"
    cv2.imwrite(str(path), cv2.cvtColor(out, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
    return str(path)


def _light(g):
    return lambda rgb: M.lin2srgb(M.srgb2lin(rgb.astype(np.float32)) * np.array(g)).astype(np.uint8)


def _clothes_and_background(rgb):
    import mediapipe as mp

    seg = M.sg().segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    s = seg.category_mask.numpy_view()[:, :, 0]
    s = cv2.resize(
        s.astype(np.uint8), (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_NEAREST
    )
    out = rgb.copy()
    out[s == 4] = (200, 30, 30)
    out[s == 0] = (40, 160, 60)
    return out


def _type(path: str) -> dict:
    m = M.measure(path)
    c = p.color_type_of(m, p.light_check(path, m))
    assert c is not None
    return c


@pytest.mark.parametrize(
    ("name", "fn"),
    [
        ("warm", _light((1.18, 1.0, 0.78))),
        ("cool", _light((0.86, 1.0, 1.22))),
        ("dark", _light((0.6, 0.6, 0.6))),
        ("clothes", _clothes_and_background),
    ],
)
def test_цветотип_сгенерированного_лица_устойчив(tmp_path, name, fn) -> None:
    base = _type(_variant(tmp_path, "base", lambda rgb: rgb))
    got = _type(_variant(tmp_path, name, fn))
    assert got["id"] == base["id"]
    for k in ("warm", "deep", "bright"):
        assert abs(got["axes"][k] - base["axes"][k]) < 0.2
