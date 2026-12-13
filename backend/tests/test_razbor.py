"""Разбор: шаги, отказ по фото, сбой рисования и запуск из оплаченного заказа."""

import uuid
from datetime import UTC, datetime

from app.application.razbor.service import Analysis, Deps, DrawJob, Drawn, process_report
from app.domain.orders.entities import Order
from app.domain.photos.entities import Photo
from app.domain.razbor.entities import OrderReport


def _order(photo_id: uuid.UUID | None) -> Order:
    return Order(
        id=uuid.uuid4(),
        draft_token_hash="x",
        user_id=None,
        photo_id=photo_id,
        product_title="Разбор",
        product_slug="razbor",
        duration_s=0,
        recipe_snapshot={"razbor": {}},
        prompt="",
        amount_kopecks=19900,
        currency="RUB",
        status="generating",
        created_at=datetime.now(UTC),
        share_token="t",
    )


def _report(order: Order) -> OrderReport:
    now = datetime.now(UTC)
    return OrderReport(
        id=uuid.uuid4(),
        order_id=order.id,
        status="queued",
        step="check",
        images_done=0,
        images_total=0,
        cost_kopecks=0,
        created_at=now,
        updated_at=now,
    )


class FakeRepo:
    def __init__(self, report: OrderReport, order: Order, photo: Photo | None) -> None:
        self.report, self.order, self.photo = report, order, photo
        self.steps: list[tuple[str, str, int]] = []

    def commit(self) -> None:
        self.steps.append((self.report.status, self.report.step, self.report.images_done))

    def queued_report_ids(self) -> list[uuid.UUID]:
        return [self.report.id]

    def regen_report_ids(self) -> list[uuid.UUID]:
        return [self.report.id] if self.report.regen_queue else []

    def claim_report(self, report_id: uuid.UUID) -> uuid.UUID | None:
        if self.report.status != "queued":
            return None
        self.report.status = "running"
        return report_id

    def report_order(self, report_id: uuid.UUID) -> tuple[OrderReport, Order] | None:
        return (self.report, self.order)

    def get_photo(self, identifier: uuid.UUID) -> Photo | None:
        return self.photo

    def colors_report_ids(self) -> list[uuid.UUID]:
        return [self.report.id]

    def get_order(self, identifier: uuid.UUID) -> Order | None:
        return self.orders.get(identifier) if hasattr(self, "orders") else None


def _deps(**kw: object) -> Deps:
    saved: dict[str, bytes] = {}
    cleaned: list[uuid.UUID] = []
    base: dict[str, object] = {
        "load_photo": lambda p: b"photo",
        "check_photo": lambda d: None,
        "analyze": lambda d: Analysis(
            report={"face": "oval"},
            jobs=[DrawJob("lob", "a"), DrawJob("bob", "b"), DrawJob("honey", "c")],
            cost_kopecks=10,
        ),
        "draw": lambda d, prompt: Drawn(b"img-" + prompt.encode(), 194),
        "save_image": saved.__setitem__,
        "max_parallel": 2,
        "cleanup_sources": lambda order: cleaned.append(order.id),
    }
    base.update(kw)
    deps = Deps(**base)  # type: ignore[arg-type]
    deps.saved = saved  # type: ignore[attr-defined]
    deps.cleaned = cleaned  # type: ignore[attr-defined]
    return deps


def _photo() -> Photo:
    return Photo(id=uuid.uuid4(), s3_key="photos/x.jpg")


def test_success_goes_through_steps_and_fulfils_order() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)
    deps = _deps()
    process_report(repo, deps, repo.report.id)
    r = repo.report
    assert (r.status, r.step, r.images_done, r.images_total) == ("succeeded", "done", 3, 3)
    assert r.cost_kopecks == 10 + 3 * 194
    assert order.status == "fulfilled"
    assert set(r.image_keys or {}) == {"lob", "bob", "honey"}
    saved = deps.saved  # type: ignore[attr-defined]
    # Три картинки, копия лица для PDF и кадр для перегенерации: исходник удаляется.
    assert len(saved) == 5
    assert f"orders/{order.id}/razbor/draw_source.jpg" in saved
    assert saved[f"orders/{order.id}/razbor/portrait.jpg"] == b"photo"
    assert deps.cleaned == [order.id]  # type: ignore[attr-defined]
    assert ("running", "check", 0) in repo.steps
    assert ("running", "analysis", 0) in repo.steps
    assert ("running", "draw", 3) in repo.steps


def test_photo_refusal_fails_before_any_paid_call() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)
    called: list[str] = []
    deps = _deps(
        check_photo=lambda d: "too_dark",
        analyze=lambda d: called.append("analyze"),
        draw=lambda d, p: called.append("draw"),
    )
    process_report(repo, deps, repo.report.id)
    assert repo.report.status == "failed"
    assert repo.report.error == "retake:too_dark"
    assert order.status == "failed"
    assert called == []
    assert deps.cleaned == [order.id]  # type: ignore[attr-defined]


def test_analysis_failure_cleans_source_photo() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)

    def analyze(data: bytes) -> Analysis:
        raise RuntimeError("model down")

    deps = _deps(analyze=analyze)
    process_report(repo, deps, repo.report.id)
    assert repo.report.status == "failed"
    assert repo.report.error == "analysis_failed"
    assert order.status == "failed"
    assert deps.cleaned == [order.id]  # type: ignore[attr-defined]


def test_one_failed_image_fails_the_whole_report() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)

    def draw(data: bytes, prompt: str) -> Drawn:
        if prompt == "b":
            raise RuntimeError("model down")
        return Drawn(b"x", 194)

    deps = _deps(draw=draw)
    process_report(repo, deps, repo.report.id)
    assert repo.report.status == "failed"
    assert (repo.report.error or "").startswith("draw_failed:bob")
    assert order.status == "failed"
    assert deps.cleaned == [order.id]  # type: ignore[attr-defined]


def test_image_that_fails_once_is_drawn_again() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)
    calls: list[str] = []

    def draw(data: bytes, prompt: str) -> Drawn:
        calls.append(prompt)
        if prompt == "b" and calls.count("b") == 1:
            raise RuntimeError("blip")
        return Drawn(b"x", 194)

    process_report(repo, _deps(draw=draw), repo.report.id)
    assert repo.report.status == "succeeded"
    assert calls.count("b") == 2


def test_second_claim_does_nothing() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)
    repo.report.status = "running"
    called: list[str] = []
    process_report(repo, _deps(check_photo=lambda d: called.append("x") or None), repo.report.id)
    assert called == []


def _looks() -> Analysis:
    return Analysis(
        report={"face": "oval"},
        jobs=[
            DrawJob("cut_lob", "lob"),
            DrawJob("look_lob__honey", "honey", base="cut_lob", fallback="lob honey"),
        ],
    )


def test_recolor_paints_over_the_drawn_cut_with_cheap_model() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)
    seen: list[tuple[bytes, str]] = []

    def recolor(data: bytes, prompt: str) -> Drawn:
        seen.append((data, prompt))
        return Drawn(b"recolored", 97)

    process_report(repo, _deps(analyze=lambda d: _looks(), recolor=recolor), repo.report.id)
    assert repo.report.status == "succeeded"
    assert seen == [(b"img-lob", "honey")]
    assert repo.report.cost_kopecks == 194 + 97


def test_failed_recolor_falls_back_to_main_model_from_photo() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)
    drawn: list[tuple[bytes, str]] = []

    def draw(data: bytes, prompt: str) -> Drawn:
        drawn.append((data, prompt))
        return Drawn(b"img", 194)

    def recolor(data: bytes, prompt: str) -> Drawn:
        raise RuntimeError("cheap model down")

    deps = _deps(analyze=lambda d: _looks(), draw=draw, recolor=recolor)
    process_report(repo, deps, repo.report.id)
    assert repo.report.status == "succeeded"
    assert (b"photo", "lob honey") in drawn


def test_failed_cut_fails_its_recolors_too() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)

    def draw(data: bytes, prompt: str) -> Drawn:
        raise RuntimeError("down")

    process_report(repo, _deps(analyze=lambda d: _looks(), draw=draw), repo.report.id)
    assert repo.report.status == "failed"
    assert (repo.report.error or "") == "draw_failed:cut_lob,look_lob__honey"


def test_unlike_image_is_redrawn_once_and_best_kept() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)
    calls: dict[str, int] = {}

    def draw(d: bytes, prompt: str) -> Drawn:
        calls[prompt] = calls.get(prompt, 0) + 1
        return Drawn(f"img-{prompt}-{calls[prompt]}".encode(), 194)

    # «a» сначала непохожа, потом похожа; «b» непохожа оба раза; «c» сразу похожа.
    scores = {b"img-a-1": 0.2, b"img-a-2": 0.8, b"img-b-1": 0.3, b"img-b-2": 0.1, b"img-c-1": 0.9}
    deps = _deps(draw=draw, likeness=lambda src, img: scores[img])
    process_report(repo, deps, repo.report.id)
    r = repo.report
    assert r.status == "succeeded"
    assert calls == {"a": 2, "b": 2, "c": 1}
    assert r.cost_kopecks == 10 + 5 * 194
    saved = deps.saved  # type: ignore[attr-defined]
    keys = r.image_keys or {}
    assert saved[keys["lob"]] == b"img-a-2"
    assert saved[keys["bob"]] == b"img-b-1"


def test_broken_likeness_never_breaks_razbor() -> None:
    photo = _photo()
    order = _order(photo.id)
    repo = FakeRepo(_report(order), order, photo)

    def boom(src: bytes, img: bytes) -> float:
        raise RuntimeError("opencv")

    process_report(repo, _deps(likeness=boom), repo.report.id)
    assert repo.report.status == "succeeded"
    assert repo.report.cost_kopecks == 10 + 3 * 194


def _done_report(order: Order, queue: list[str]) -> OrderReport:
    r = _report(order)
    r.status, r.step = "succeeded", "done"
    r.report = {"looks": [{"key": "studio_1"}, {"key": "studio_2"}]}
    r.image_keys = {
        "studio_1": f"orders/{order.id}/razbor/studio_1.jpg",
        "studio_2": f"orders/{order.id}/razbor/studio_2.jpg",
    }
    r.regen_queue = queue
    r.regenerations_used = len(queue)
    return r


def test_regeneration_drops_pdf_with_bought_colors_too() -> None:
    from app.application.razbor.service import regenerate_images

    order = _order(None)
    report = _done_report(order, ["studio_1"])
    report.color_sets = [{"look": "studio_2", "status": "done", "order_id": "x", "looks": []}]
    repo = FakeRepo(report, order, None)
    deleted: list[str] = []
    deps = _deps(
        regen_look=lambda report, variant: ({"key": variant}, f"look {variant}"),
        delete_image=deleted.append,
    )
    assert regenerate_images(repo, deps, repo.report.id) == 1
    base = f"orders/{order.id}/razbor"
    # С купленным набором PDF лежит как razbor-v9-c1.pdf, иначе отдался бы старый.
    assert f"{base}/razbor-v9.pdf" in deleted
    assert f"{base}/razbor-v9-c1.pdf" in deleted


def test_regeneration_redraws_from_saved_frame_and_drops_stale_files() -> None:
    from app.application.razbor.service import regenerate_images

    order = _order(None)
    repo = FakeRepo(_done_report(order, ["studio_1"]), order, None)
    loaded: list[str] = []
    deleted: list[str] = []

    def load(key: str) -> bytes:
        loaded.append(key)
        return b"frame"

    deps = _deps(
        load_photo=load,
        regen_look=lambda report, variant: (
            {"key": variant, "cut": {"id": "new_cut"}},
            f"same look {variant}",
        ),
        delete_image=deleted.append,
    )
    assert regenerate_images(repo, deps, repo.report.id) == 1
    r = repo.report
    base = f"orders/{order.id}/razbor"
    assert loaded == [f"{base}/draw_source.jpg"]
    new = (r.image_keys or {})["studio_1"]
    assert new.startswith(f"{base}/studio_1-")
    assert new.endswith(".jpg")
    assert deps.saved[new] == b"img-same look studio_1"  # type: ignore[attr-defined]
    assert (r.image_keys or {})["studio_2"] == f"{base}/studio_2.jpg"
    assert not r.regen_queue
    assert (r.regenerations_used, r.cost_kopecks) == (1, 194)
    assert deleted == [f"{base}/studio_1.jpg", f"{base}/razbor-v9.pdf"]
    # Текст образа на сайте и в PDF меняется вместе с картинкой, соседний образ не трогаем.
    assert r.report == {
        "looks": [{"key": "studio_1", "cut": {"id": "new_cut"}}, {"key": "studio_2"}]
    }


def test_failed_regeneration_gives_the_attempt_back() -> None:
    from app.application.razbor.service import regenerate_images

    order = _order(None)
    repo = FakeRepo(_done_report(order, ["studio_2"]), order, None)

    def broken(photo: bytes, prompt: str) -> Drawn:
        raise RuntimeError("model down")

    deps = _deps(draw=broken, regen_look=lambda report, variant: ({"key": variant}, "p"))
    assert regenerate_images(repo, deps, repo.report.id) == 0
    r = repo.report
    assert not r.regen_queue
    assert r.regenerations_used == 0
    assert (r.image_keys or {})["studio_2"] == f"orders/{order.id}/razbor/studio_2.jpg"
    assert r.report == {"looks": [{"key": "studio_1"}, {"key": "studio_2"}]}


def test_old_razbor_without_frame_prepares_it_from_portrait() -> None:
    from app.application.razbor.service import regenerate_images

    order = _order(None)
    repo = FakeRepo(_done_report(order, ["studio_1"]), order, None)
    base = f"orders/{order.id}/razbor"

    def load(key: str) -> bytes:
        if key.endswith("draw_source.jpg"):
            raise KeyError(key)
        return b"portrait"

    deps = _deps(
        load_photo=load,
        regen_look=lambda report, variant: ({"key": variant}, "p"),
        prepare_for_draw=lambda jpeg: Drawn(b"framed-" + jpeg, 97),
    )
    assert regenerate_images(repo, deps, repo.report.id) == 1
    assert deps.saved[f"{base}/draw_source.jpg"] == b"framed-portrait"  # type: ignore[attr-defined]
    assert repo.report.cost_kopecks == 97 + 194


def _colors_report(order: Order, child: Order) -> OrderReport:
    r = _done_report(order, [])
    r.regen_queue = None
    r.color_sets = [
        {
            "look": "studio_1",
            "order_id": str(child.id),
            "status": "queued",
            "looks": [{"key": f"studio_1_c{i}", "shade": {"id": f"s{i}"}} for i in (1, 2)],
        }
    ]
    return r


def test_colors_recolor_the_ready_look_and_fulfil_the_upsell() -> None:
    from app.application.razbor.service import draw_color_sets

    order, child = _order(None), _order(None)
    order.user_id = uuid.uuid4()
    repo = FakeRepo(_colors_report(order, child), order, None)
    repo.orders = {child.id: child}  # type: ignore[attr-defined]
    base = f"orders/{order.id}/razbor"
    loaded: list[str] = []
    mailed: list[uuid.UUID] = []

    def load(key: str) -> bytes:
        loaded.append(key)
        return b"look" if key.endswith("studio_1.jpg") else b"frame"

    def recolor(img: bytes, prompt: str) -> Drawn:
        return Drawn(img + b"-" + prompt.encode(), 97)

    deps = _deps(
        load_photo=load,
        recolor=recolor,
        colors_prompts=lambda look: (f"tint {look['key']}", f"full {look['key']}"),
        notify_colors=lambda o: mailed.append(o.id),
    )
    result = draw_color_sets(repo, deps, repo.report.id)
    r = repo.report
    assert (result.drawn, result.failed_orders) == (2, ())
    # Первое письмо ушло до покупки, поэтому свежий PDF с набором уходит ещё раз.
    assert mailed == [order.id]
    assert loaded == [f"{base}/studio_1.jpg", f"{base}/draw_source.jpg"]
    keys = r.image_keys or {}
    assert deps.saved[keys["studio_1_c1"]] == b"look-tint studio_1_c1"  # type: ignore[attr-defined]
    assert deps.saved[keys["studio_1_c2"]] == b"look-tint studio_1_c2"  # type: ignore[attr-defined]
    assert keys["studio_1"] == f"{base}/studio_1.jpg"
    assert (r.color_sets or [])[0]["status"] == "done"
    assert (child.status, r.cost_kopecks) == ("fulfilled", 2 * 97)


def test_colors_failure_marks_upsell_for_refund_and_keeps_drawn() -> None:
    from app.application.razbor.service import draw_color_sets

    order, child = _order(None), _order(None)
    order.user_id = uuid.uuid4()
    repo = FakeRepo(_colors_report(order, child), order, None)
    repo.orders = {child.id: child}  # type: ignore[attr-defined]
    mailed: list[uuid.UUID] = []

    def recolor(img: bytes, prompt: str) -> Drawn:
        if prompt.endswith("c2"):
            raise RuntimeError("model down")
        return Drawn(b"ok", 97)

    def draw(photo: bytes, prompt: str) -> Drawn:
        raise RuntimeError("model down")

    deps = _deps(
        recolor=recolor,
        draw=draw,
        colors_prompts=lambda look: (f"tint {look['key']}", f"full {look['key']}"),
        notify_colors=lambda o: mailed.append(o.id),
    )
    result = draw_color_sets(repo, deps, repo.report.id)
    r = repo.report
    assert (result.drawn, result.failed_orders) == (1, (child.id,))
    assert mailed == []
    assert "studio_1_c1" in (r.image_keys or {})
    assert "studio_1_c2" not in (r.image_keys or {})
    assert (r.color_sets or [])[0]["status"] == "failed"
    assert child.status == "failed"
    # Повторный запуск не трогает закрытый набор.
    assert draw_color_sets(repo, deps, repo.report.id).drawn == 0


def test_color_shades_are_other_shades_of_the_color_type() -> None:
    from app.infrastructure.razbor.engine import pipeline
    from app.infrastructure.razbor.engine_adapter import colors_prompts, pick_color_shades

    listed = pipeline.shade_list("deep_winter", 2)
    own, other = listed[0], listed[1]

    def look(key: str, shade: dict[str, object]) -> dict[str, object]:
        return {
            "key": key,
            "cut": {"id": "lob", "name": "Лоб", "length": "medium", "description": "d"},
            "shade": {"id": shade["id"], "level": shade["level"]},
            "technique": {"id": "color_drenching", "name": "", "note": ""},
            "outfit": {"style": "top", "hex": "#000000"},
            "gender": "female",
        }

    report = {
        "color_type": {"id": "deep_winter"},
        "hair_level": 2,
        "looks": [look("studio_1", own), look("studio_2", other)],
    }
    picked = pick_color_shades(report, "studio_1", 4)
    ids = [p["shade"]["id"] for p in picked]
    assert len(ids) == 4
    assert len(set(ids)) == 4
    assert own["id"] not in ids
    allowed = {c["id"] for c in pipeline.shade_list("deep_winter")}
    assert set(ids) <= allowed
    # Оттенки, которых ещё нет в разборе, идут раньше уже показанных.
    assert other["id"] not in ids[:-1]
    assert pick_color_shades(report, "studio_9", 4) == []
    tint, full = colors_prompts({**report["looks"][0], **picked[0]})  # type: ignore[dict-item]
    assert picked[0]["shade"]["hex"] in tint
    assert "exact same hairstyle" in tint
    assert "studio" in full
