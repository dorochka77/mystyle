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

    def claim_report(self, report_id: uuid.UUID) -> uuid.UUID | None:
        if self.report.status != "queued":
            return None
        self.report.status = "running"
        return report_id

    def report_order(self, report_id: uuid.UUID) -> tuple[OrderReport, Order] | None:
        return (self.report, self.order)

    def get_photo(self, identifier: uuid.UUID) -> Photo | None:
        return self.photo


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
    # Три картинки и копия лица для PDF: исходник после разбора удаляется.
    assert len(saved) == 4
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
