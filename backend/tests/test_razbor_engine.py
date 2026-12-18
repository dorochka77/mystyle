import json
from pathlib import Path

from app.infrastructure.razbor import mock
from app.infrastructure.razbor.engine_adapter import build_analysis

FIXTURE = Path(__file__).parent / "fixtures" / "razbor_result.json"


def test_ответ_модели_собирается_в_отчёт_и_восемь_образов() -> None:
    res = json.loads(FIXTURE.read_text(encoding="utf-8"))
    a = build_analysis(res, 12)
    keys = [j.key for j in a.jobs]
    assert keys == [f"studio_{i}" for i in range(1, 9)]
    assert a.cost_kopecks == 12
    assert all("same woman" in j.prompt and "daytime makeup" in j.prompt for j in a.jobs)
    looks = a.report["looks"]
    assert isinstance(looks, list)
    assert len(looks) == 8
    assert [lk["key"] for lk in looks] == keys
    pairs = {(lk["shade"]["id"], lk["technique"]["id"]) for lk in looks}
    assert len(pairs) == 8
    assert all(lk["shade"]["hex"].startswith("#") and lk["cut"]["name"] for lk in looks)
    shades = a.report["hair_colors"]
    assert isinstance(shades, list)
    assert all(s["hex"].startswith("#") and s["name"] for s in shades)


def test_заглушка_не_ходит_в_платные_модели() -> None:
    assert mock.check(b"x") is None
    a = mock.analyze(b"x")
    assert a.cost_kopecks == 0
    drawn = mock.draw(b"x", "p")
    assert drawn.cost_kopecks == 0
    assert drawn.data[:2] == b"\xff\xd8"


def test_shape_probs_mirror_invariant() -> None:
    """Зеркальное отражение точек и фото даёт ту же форму лица и те же вероятности."""
    import cv2
    import mediapipe as mp
    import numpy as np
    import pytest

    from app.infrastructure.razbor.engine import measure as m_mod
    from app.infrastructure.razbor.engine import pipeline as p_mod

    pts = np.load("tests/fixtures/face-landmarks.npy")
    orig = p_mod.shape_probs(pts)
    mir = p_mod.shape_probs(p_mod.mirror_landmarks(pts))
    assert orig.keys() == mir.keys()
    for k in orig:
        assert orig[k] == pytest.approx(mir[k], abs=1e-12)
    assert p_mod.shape_candidates(pts) == p_mod.shape_candidates(p_mod.mirror_landmarks(pts))

    # Проверяем и на реальном зеркальном изображении через MediaPipe
    bgr = cv2.imread("tests/fixtures/generated-face.jpg")
    h, w = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    r1 = m_mod.lm().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    r2 = m_mod.lm().detect(
        mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb[:, ::-1]))
    )
    p1 = np.array([[p.x * w, p.y * h] for p in r1.face_landmarks[0]])
    p2 = np.array([[p.x * w, p.y * h] for p in r2.face_landmarks[0]])
    assert p_mod.shape_from_landmarks(p1) == p_mod.shape_from_landmarks(p2)


def test_measure_yaw_flags_excessive_turn() -> None:
    import numpy as np

    from app.infrastructure.razbor.engine import measure as m_mod

    pts = np.zeros((478, 2), dtype=float)
    pts[33] = [-30.0, -20.0]
    pts[263] = [30.0, -20.0]
    pts[1] = [0.0, 0.0]
    pts[234] = [-50.0, 0.0]
    pts[454] = [50.0, 0.0]
    assert m_mod.measure_yaw(pts) == 0.0

    # Сильный поворот головы: нос сильно смещён к одной скуле
    pts_turned = pts.copy()
    pts_turned[1] = [30.0, 0.0]
    yaw = m_mod.measure_yaw(pts_turned)
    assert yaw > m_mod.YAW_WARN
