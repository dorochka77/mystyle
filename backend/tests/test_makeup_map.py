"""Карта макияжа на лучшем образе: зоны по точкам лица, запасная схема и место в разборе."""

import io
import uuid
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.application.razbor.service import backfill_makeup_maps, best_look, process_report
from app.domain.razbor.entities import MAKEUP_MAP
from tests.test_razbor import FakeRepo, _deps, _done_report, _order, _photo, _report

FACES = Path(__file__).resolve().parents[2] / "docs" / "razbor" / "design" / "mockups" / "faces"


def _face(n: int) -> bytes:
    return (FACES / f"face-{n}.png").read_bytes()


@pytest.mark.parametrize(("n", "shape"), [(1, "oval"), (2, "round"), (4, "heart"), (6, "oblong")])
def test_zones_lie_on_the_face(n: int, shape: str) -> None:
    from app.infrastructure.razbor.makeup_map import detect, plan

    rgb = np.asarray(Image.open(io.BytesIO(_face(n))).convert("RGB"))
    pts = detect(rgb)
    assert pts is not None
    pl = plan(pts, shape)
    x0, x1 = pts[234][0], pts[454][0]
    top, chin = pts[10][1], pts[152][1]
    assert pl.spots
    assert (len(pl.badges), len(pl.brows)) == (4, 2)
    for sp in pl.spots:
        assert x0 - 1 <= sp.cx <= x1 + 1
        assert top - 0.1 * (chin - top) <= sp.cy <= chin + 0.05 * (chin - top)
    blush = [sp for sp in pl.spots if sp.kind == "blush"]
    # Румяна симметричны: по одной на каждой щеке, ниже глаз и выше уголков рта.
    assert len(blush) == 2
    assert blush[0].cx < (x0 + x1) / 2 < blush[1].cx
    for sp in blush:
        assert pts[159][1] < sp.cy < pts[61][1]


def test_render_gives_portrait_jpeg_for_a_face() -> None:
    from app.infrastructure.razbor.makeup_map import for_report

    report = {"face_shape": {"id": "diamond"}, "color_type": {"id": "light_summer"}}
    out = for_report(_face(5), report)
    assert out is not None
    with Image.open(io.BytesIO(out)) as im:
        assert (im.format, im.size) == ("JPEG", (960, 1200))


def test_no_face_or_broken_image_falls_back_to_drawing() -> None:
    from app.infrastructure.razbor.makeup_map import for_report

    buf = io.BytesIO()
    Image.new("RGB", (400, 500), (200, 190, 180)).save(buf, "PNG")
    report = {"face_shape": {"id": "oval"}, "color_type": {"id": "light_summer"}}
    assert for_report(buf.getvalue(), report) is None
    assert for_report(b"not an image", report) is None
    # Мужчинам остаётся схема ухода: цветные зоны на мужском фото выглядят чужеродно.
    assert for_report(_face(1), {**report, "gender": "male"}) is None


def test_best_look_is_first_drawn_look() -> None:
    report = {"looks": [{"key": "studio_1"}, {"key": "studio_2"}]}
    assert best_look(report, {"studio_2": "k2"}) == "studio_2"
    assert best_look(report, {"studio_1": "k1", "studio_2": "k2"}) == "studio_1"
    assert best_look({}, {"studio_1": "k1"}) is None


def test_razbor_saves_map_from_best_look() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)
    seen: list[bytes] = []

    def mk(report: dict[str, object], img: bytes) -> bytes:
        seen.append(img)
        return b"map"

    from app.application.razbor.service import Analysis, DrawJob

    deps = _deps(
        analyze=lambda d: Analysis(
            report={"looks": [{"key": "lob"}, {"key": "bob"}]},
            jobs=[DrawJob("lob", "a"), DrawJob("bob", "b")],
        ),
        makeup_map=mk,
    )
    process_report(repo, deps, repo.report.id)
    key = (repo.report.image_keys or {})[MAKEUP_MAP]
    assert key.startswith(f"orders/{order.id}/razbor/makeup_map-")
    assert deps.saved[key] == b"map"  # type: ignore[attr-defined]
    assert seen == [b"img-a"]
    assert repo.report.status == "succeeded"


def test_broken_map_never_breaks_razbor() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)

    def boom(report: dict[str, object], img: bytes) -> bytes:
        raise RuntimeError("landmarks")

    process_report(repo, _deps(makeup_map=boom), repo.report.id)
    assert repo.report.status == "succeeded"
    assert MAKEUP_MAP not in (repo.report.image_keys or {})


def test_regenerating_best_look_redraws_the_map() -> None:
    from app.application.razbor.service import regenerate_images

    order = _order(None)
    report = _done_report(order, ["studio_1"])
    old_map = f"orders/{order.id}/razbor/makeup_map-old.jpg"
    report.image_keys = {**(report.image_keys or {}), MAKEUP_MAP: old_map}
    repo = FakeRepo(report, order, None)
    deleted: list[str] = []
    deps = _deps(
        regen_look=lambda report, variant: ({"key": variant}, f"look {variant}"),
        delete_image=deleted.append,
        makeup_map=lambda report, img: b"map:" + img,
    )
    assert regenerate_images(repo, deps, repo.report.id) == 1
    new_map = (repo.report.image_keys or {})[MAKEUP_MAP]
    assert new_map != old_map
    assert deps.saved[new_map] == b"map:img-look studio_1"  # type: ignore[attr-defined]
    assert old_map in deleted


class MapRepo(FakeRepo):
    def map_candidate_ids(self) -> list[uuid.UUID]:
        return [self.report.id]


def test_old_razbor_gets_map_once_and_pdf_is_rebuilt() -> None:
    order = _order(None)
    repo = MapRepo(_done_report(order, []), order, None)
    deleted: list[str] = []
    deps = _deps(
        load_photo=lambda key: b"look",
        delete_image=deleted.append,
        makeup_map=lambda report, img: b"map",
    )
    assert backfill_makeup_maps(repo, deps) == 1
    assert MAKEUP_MAP in (repo.report.image_keys or {})
    assert f"orders/{order.id}/razbor/razbor-v9.pdf" in deleted
    assert (repo.report.report or {}).get("makeup_map_tried") is True
    # Второй проход ничего не трогает, а неудачная попытка не повторяется.
    assert backfill_makeup_maps(repo, deps) == 0
    order2 = _order(None)
    repo2 = MapRepo(_done_report(order2, []), order2, None)
    deps2 = _deps(load_photo=lambda key: b"look", makeup_map=lambda report, img: None)
    assert backfill_makeup_maps(repo2, deps2) == 0
    assert MAKEUP_MAP not in (repo2.report.image_keys or {})
    assert (repo2.report.report or {}).get("makeup_map_tried") is True


def test_pdf_page_shows_map_or_drawing() -> None:
    from app.infrastructure.razbor.pdf_style import makeup_page
    from app.infrastructure.razbor.style_guide import with_style_guide

    rep = with_style_guide({"face_shape": {"id": "heart"}, "color_type": {"id": "light_summer"}})
    with_map = makeup_page(rep, 7, 7, b"\xff\xd8map")
    assert '<img class="map" src="data:image/jpeg;base64,' in with_map
    assert "image/svg+xml" not in with_map.split('class="fc"')[1].split("</div>")[0]
    drawing = makeup_page(rep, 7, 7)
    assert 'class="map"' not in drawing
    assert "image/svg+xml" in drawing
