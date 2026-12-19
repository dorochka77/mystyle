import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.retention.service import purge, purge_free_previews, purge_orders, purge_razbor_results
from app.domain.photos.keys import frame_key
from app.infrastructure.persistence.models import (
    FreePreview,
    LoginChallenge,
    Order,
    OrderReport,
    OrderVideo,
    PaymentAttempt,
    Photo,
    Product,
)
from app.infrastructure.persistence.session import Base
from app.infrastructure.retention.repository import SqlRepository as RetentionRepository
from tests.fakes import template

NOW = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s


def photo(db: Session, key: str, expires: datetime) -> Photo:
    p = Photo(
        id=uuid.uuid4(),
        draft_token_hash="h",
        s3_key=key,
        width=1,
        height=1,
        size_bytes=1,
        expires_at=expires,
    )
    db.add(p)
    db.commit()
    return p


def test_purges_only_expired_photos_without_order(db: Session) -> None:
    db.add(template(id=1, slug="noir", title="Нуар", prompt="p", price_kopecks=25000))
    old = photo(db, "old", NOW - timedelta(minutes=1))
    fresh = photo(db, "fresh", NOW + timedelta(hours=1))
    ordered = photo(db, "ordered", NOW - timedelta(days=2))
    db.add(
        Order(
            product_title="Кино-нуар",
            product_slug="noir",
            prompt="secret prompt",
            id=uuid.uuid4(),
            draft_token_hash="h",
            photo_id=ordered.id,
            product_id=1,
            duration_s=10,
            amount_kopecks=25000,
            currency="RUB",
            status="paid",
        )
    )
    db.commit()
    deleted: list[str] = []
    assert purge(RetentionRepository(db), deleted.append, NOW) == (1, 0)
    assert deleted == ["old", frame_key(old.id)]
    left = {p.s3_key for p in db.scalars(select(Photo))}
    assert left == {"fresh", "ordered"}
    assert old.s3_key not in left
    assert fresh.s3_key in left


def test_file_error_keeps_record(db: Session) -> None:
    photo(db, "old", NOW - timedelta(minutes=1))

    def boom(key: str) -> None:
        raise RuntimeError("s3 down")

    with pytest.raises(RuntimeError):
        purge(RetentionRepository(db), boom, NOW)
    db.rollback()
    assert db.scalars(select(Photo)).one().s3_key == "old"


def test_purges_old_login_codes(db: Session) -> None:
    for age in (timedelta(days=2), timedelta(hours=1)):
        db.add(
            LoginChallenge(
                id=uuid.uuid4(),
                email_hash="e",
                code_hash="c",
                attempts=0,
                expires_at=NOW - age + timedelta(minutes=10),
                resend_after=NOW - age,
                created_at=NOW - age,
            )
        )
    db.commit()
    assert purge(RetentionRepository(db), lambda k: None, NOW) == (0, 1)
    assert len(db.scalars(select(LoginChallenge)).all()) == 1


def _order(
    db: Session,
    p: Photo,
    status: str,
    created: datetime,
    finished: datetime | None = None,
    video: str | None = None,
    order_id: uuid.UUID | None = None,
) -> Order:
    if db.get(Product, 1) is None:
        db.add(template(id=1, slug="noir", title="Нуар", prompt="p", price_kopecks=25000))
    o = Order(
        product_title="Кино-нуар",
        product_slug="noir",
        prompt="secret prompt",
        id=order_id or uuid.uuid4(),
        draft_token_hash="h",
        photo_id=p.id,
        product_id=1,
        duration_s=10,
        amount_kopecks=39000,
        currency="RUB",
        status=status,
        created_at=created,
        paid_at=created if status != "awaiting_payment" else None,
    )
    db.add(o)
    if finished is not None:
        db.add(
            OrderVideo(
                order_id=o.id,
                provider="mock",
                model="m",
                resolution="720p",
                status="succeeded",
                video_s3_key=video,
                finished_at=finished,
            )
        )
    db.commit()
    return o


def test_order_photo_removed_at_completion_video_after_30(db: Session) -> None:
    old = photo(db, "old", NOW - timedelta(days=40))
    _order(db, old, "fulfilled", NOW - timedelta(days=40), NOW - timedelta(days=31), "v-old")
    mid = photo(db, "mid", NOW - timedelta(days=20))
    _order(db, mid, "fulfilled", NOW - timedelta(days=20), NOW - timedelta(days=8), "v-mid")
    fresh = photo(db, "fresh", NOW - timedelta(days=6))
    _order(db, fresh, "fulfilled", NOW - timedelta(days=6), NOW - timedelta(days=6), "v-fresh")
    making = photo(db, "making", NOW - timedelta(days=40))
    _order(db, making, "generating", NOW - timedelta(days=40))
    deleted: list[str] = []
    assert purge_orders(RetentionRepository(db), deleted.append, NOW) == 3
    assert sorted(deleted) == sorted(
        ["old", frame_key(old.id), "v-old", "mid", frame_key(mid.id), "fresh", frame_key(fresh.id)]
    )
    assert (old.status, mid.status) == ("purged", "purged")
    assert fresh.status == "purged"
    assert db.scalars(select(Order)).all()  # заказы остаются для учёта
    gens = {g.video_s3_key for g in db.scalars(select(OrderVideo))}
    assert gens == {None, "v-mid", "v-fresh"}  # ролик живёт 30 дней
    # Повторный проход ничего не трогает.
    assert purge_orders(RetentionRepository(db), deleted.append, NOW) == 0


def test_refunded_order_photo_deleted_without_extra_retention(db: Session) -> None:
    p = photo(db, "ref", NOW - timedelta(days=10))
    _order(db, p, "refunded", NOW - timedelta(days=10), NOW - timedelta(days=8))
    deleted: list[str] = []
    assert purge_orders(RetentionRepository(db), deleted.append, NOW) == 1
    assert deleted == ["ref", frame_key(p.id)]


def test_unpaid_order_photo_after_3_days_unless_payment_open(db: Session) -> None:
    a = photo(db, "abandoned", NOW - timedelta(days=4))
    _order(db, a, "awaiting_payment", NOW - timedelta(days=4))
    b = photo(db, "pending", NOW - timedelta(days=4))
    ob = _order(db, b, "awaiting_payment", NOW - timedelta(days=4))
    db.add(
        PaymentAttempt(
            order_id=ob.id,
            provider="fake",
            idempotence_key="k",
            amount_kopecks=39000,
            status="pending",
        )
    )
    c = photo(db, "fresh-unpaid", NOW - timedelta(days=1))
    _order(db, c, "awaiting_payment", NOW - timedelta(days=1))
    db.commit()
    deleted: list[str] = []
    purge_orders(RetentionRepository(db), deleted.append, NOW)
    assert deleted == ["abandoned", frame_key(a.id)]


def test_shared_photo_waits_for_every_order(db: Session) -> None:
    p = photo(db, "shared", NOW - timedelta(days=40))
    _order(db, p, "fulfilled", NOW - timedelta(days=40), NOW - timedelta(days=31), "v1")
    _order(db, p, "generating", NOW - timedelta(days=5))
    deleted: list[str] = []
    purge_orders(RetentionRepository(db), deleted.append, NOW)
    assert deleted == ["v1"]  # фото нужно второму заказу
    assert p.status != "purged"


def test_blocked_first_page_does_not_starve_later_sources(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.application.retention import service

    monkeypatch.setattr(service, "BATCH_SIZE", 2)
    shared = photo(db, "shared-busy", NOW - timedelta(days=40))
    for number in range(1, 4):
        _order(db, shared, "fulfilled", NOW - timedelta(days=40), order_id=uuid.UUID(int=number))
    _order(db, shared, "generating", NOW - timedelta(days=40), order_id=uuid.UUID(int=10))
    ready = photo(db, "ready-to-purge", NOW - timedelta(days=40))
    _order(db, ready, "fulfilled", NOW - timedelta(days=40), order_id=uuid.UUID(int=4))
    deleted: list[str] = []
    assert purge_orders(RetentionRepository(db), deleted.append, NOW) == 1
    assert deleted == ["ready-to-purge", frame_key(ready.id)]
    assert shared.status != "purged"
    assert purge_orders(RetentionRepository(db), deleted.append, NOW) == 0


def report(db: Session, finished: datetime, status: str = "succeeded") -> OrderReport:
    r = OrderReport(
        id=uuid.uuid4(),
        order_id=uuid.uuid4(),
        status=status,
        step="done",
        report={"face": "oval"},
        image_keys={"lob": "k/lob.jpg"},
        finished_at=finished,
        created_at=finished,
    )
    db.add(r)
    db.commit()
    return r


def test_purges_razbor_after_30_days(db: Session) -> None:
    old = report(db, NOW - timedelta(days=31))
    fresh = report(db, NOW - timedelta(days=29))
    running = report(db, NOW - timedelta(days=40), status="running")
    deleted: list[str] = []
    assert purge_razbor_results(RetentionRepository(db), deleted.append, NOW) == 1
    base = f"orders/{old.order_id}/razbor"
    assert deleted == [
        "k/lob.jpg",
        f"{base}/portrait.jpg",
        f"{base}/draw_source.jpg",
        f"{base}/razbor-v9.pdf",
        f"{base}/razbor.pdf",
        f"{base}/razbor-v5.pdf",
        f"{base}/razbor-v6.pdf",
        f"{base}/razbor-v7.pdf",
        f"{base}/razbor-v8.pdf",
        *(f"{base}/razbor-v9-c{n}.pdf" for n in range(1, 13)),
        *(f"{base}/razbor-v7-c{n}.pdf" for n in range(1, 13)),
        *(f"{base}/razbor-v8-c{n}.pdf" for n in range(1, 13)),
    ]
    db.refresh(old)
    assert (old.report, old.image_keys, old.purged_at is not None) == (None, None, True)
    assert fresh.report is not None
    assert running.report is not None
    # Повторный проход ничего не трогает.
    assert purge_razbor_results(RetentionRepository(db), deleted.append, NOW) == 0


def test_purges_free_previews_after_7_days_and_clears_legacy_embeddings(db: Session) -> None:
    p_old = photo(db, "p-old", NOW - timedelta(days=10))
    p_fresh = photo(db, "p-fresh", NOW - timedelta(days=2))
    old = FreePreview(
        id=uuid.uuid4(),
        photo_id=p_old.id,
        draft_token_hash="d-old",
        visitor_hash="v-old",
        device_hash="dev-old",
        ip_hash="ip-old",
        day="2026-12-10",
        status="succeeded",
        report={"summary": "old"},
        image_key=f"free-previews/{uuid.uuid4()}/look_wm.jpg",
        face_embedding=[0.1, 0.2],
        created_at=NOW - timedelta(days=8),
        finished_at=NOW - timedelta(days=8),
    )
    fresh = FreePreview(
        id=uuid.uuid4(),
        photo_id=p_fresh.id,
        draft_token_hash="d-fresh",
        visitor_hash="v-fresh",
        device_hash="dev-fresh",
        ip_hash="ip-fresh",
        day="2026-12-17",
        status="succeeded",
        report={"summary": "fresh"},
        image_key=f"free-previews/{uuid.uuid4()}/look_wm.jpg",
        face_embedding=[0.3, 0.4],
        created_at=NOW - timedelta(days=2),
        finished_at=NOW - timedelta(days=2),
    )
    db.add_all([old, fresh])
    db.commit()
    old_key = old.image_key
    fresh_key = fresh.image_key

    deleted: list[str] = []
    assert purge_free_previews(RetentionRepository(db), deleted.append, NOW) == 1
    assert deleted == [old_key]

    db.refresh(old)
    db.refresh(fresh)
    assert (old.image_key, old.report, old.face_embedding) == (None, None, None)
    # Свежее превью остаётся, но устаревший вектор лица очищен сразу.
    assert fresh.image_key == fresh_key
    assert fresh.report == {"summary": "fresh"}
    assert fresh.face_embedding is None
    # Повторный проход ничего не трогает.
    assert purge_free_previews(RetentionRepository(db), deleted.append, NOW) == 0
