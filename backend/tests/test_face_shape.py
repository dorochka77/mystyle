import json
from pathlib import Path

import numpy as np
import pytest

from app.infrastructure.razbor.engine import pipeline

CATALOG = Path(pipeline.__file__).parents[1] / "assets" / "catalog" / "face-shapes.json"
LANDMARKS = Path(__file__).parent / "fixtures" / "face-landmarks.npy"


@pytest.fixture(scope="module")
def points() -> np.ndarray:
    """478 точек MediaPipe сгенерированного лица (faces-11/09), самого фото в репозитории нет."""
    return np.load(LANDMARKS).astype(float)


def test_вероятности_по_формам_из_каталога(points: np.ndarray) -> None:
    ids = {c["id"] for c in json.loads(CATALOG.read_text(encoding="utf-8"))}
    pr = pipeline.shape_probs(points)
    assert set(pr) <= ids
    assert abs(sum(pr.values()) - 1) < 1e-6


def test_не_зависит_от_масштаба_сдвига_и_наклона(points: np.ndarray) -> None:
    t = np.deg2rad(8)
    R = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    moved = (points - 300) @ R.T * 1.7 + 40
    a, b = pipeline.shape_probs(points), pipeline.shape_probs(moved)
    assert all(abs(a[k] - b[k]) < 1e-3 for k in a)


def test_при_сомнении_две_формы(points: np.ndarray, monkeypatch: pytest.MonkeyPatch) -> None:
    top = max(pipeline.shape_probs(points).values())
    monkeypatch.setattr(pipeline, "SHAPE_SURE", top + 0.01)
    assert len(pipeline.shape_candidates(points)) == 2
    monkeypatch.setattr(pipeline, "SHAPE_SURE", top - 0.01)
    assert len(pipeline.shape_candidates(points)) == 1


def test_модель_выбирает_только_из_кандидатов() -> None:
    prompt = pipeline.build_prompt("female", ["oval", "heart"], ["bright_winter"], 5)
    block = prompt.split("ФОРМЫ ЛИЦА:")[1].split("ЦВЕТОТИПЫ:")[0]
    assert "oval |" in block
    assert "heart |" in block
    assert "round |" not in block
    a = {"face_shape": {"id": "round"}}
    assert "face_shape" in pipeline.validate(a, "female", ["oval", "heart"], None)
    a = {"face_shape": {"id": "heart"}}
    assert "face_shape" not in pipeline.validate(a, "female", ["oval", "heart"], None)
