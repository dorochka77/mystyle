"""Реальные конкурентные транзакции. Только отдельная тестовая БД из окружения."""

import os
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.application.generation.service import _claim_submission
from app.infrastructure.admin.repository import SqlRepository as SqlAdminRepository
from app.infrastructure.config import get_settings
from app.infrastructure.generation.catalog import video_models
from app.infrastructure.generation.repository import SqlRepository as OrderVideoRepository
from app.infrastructure.orders.repository import SqlRepository as SqlOrdersRepository
from app.infrastructure.persistence.models import (
    Order,
    OrderVideo,
    Photo,
    Product,
    Template,
    TemplateRun,
    User,
)
from app.infrastructure.persistence.session import Base
from app.infrastructure.retention.repository import SqlRepository as RetentionRepository
from tests.fakes import category, template

URL = os.getenv("VG_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="VG_INTEGRATION_DATABASE_URL not set")


@pytest.fixture
def database() -> Iterator[tuple[sessionmaker[Session], list[uuid.UUID]]]:
    assert URL is not None
    engine = create_engine(URL, pool_size=10, max_overflow=2)
    schema = "test_capacity_" + uuid.uuid4().hex
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    scoped = engine.execution_options(schema_translate_map={None: schema})
    try:
        Base.metadata.create_all(scoped)
        sessions = sessionmaker(scoped, expire_on_commit=False)
        with sessions() as session:
            user = User(email="concurrency@example.com")
            group = category()
            sealed = template(
                slug="concurrency",
                title="Concurrent",
                prompt="p",
                category_id=group.id,
            )
            session.add_all([group, user, sealed])
            session.flush()
            photos = [
                Photo(
                    draft_token_hash="h",
                    s3_key=f"test/{i}.jpg",
                    width=720,
                    height=1280,
                    size_bytes=1,
                    status="checked",
                    expires_at=datetime.now(UTC) + timedelta(days=1),
                )
                for i in range(50)
            ]
            session.add_all(photos)
            session.flush()
            orders = [
                Order(
                    product_title="Кино-нуар",
                    product_slug="noir",
                    prompt="secret prompt",
                    draft_token_hash="h",
                    user_id=user.id,
                    photo_id=photo.id,
                    product_id=sealed.id,
                    duration_s=10,
                    amount_kopecks=10000,
                    status="generating",
                )
                for photo in photos
            ]
            session.add_all(orders)
            session.flush()
            jobs = [
                OrderVideo(
                    order_id=order.id,
                    provider="test",
                    model="test",
                    resolution="720p",
                    status="queued",
                )
                for order in orders
            ]
            session.add_all(jobs)
            session.commit()
            ids = [job.id for job in jobs]
        yield sessions, ids
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def test_fifty_parallel_claims_reserve_only_provider_capacity(
    database: tuple[sessionmaker[Session], list[uuid.UUID]],
) -> None:
    sessions, ids = database

    def claim(gid: uuid.UUID) -> bool:
        with sessions() as session:
            generation = session.get(OrderVideo, gid)
            assert generation is not None
            return _claim_submission(OrderVideoRepository(session), generation, 7)

    # Все 50 заказов одновременно конкурируют за семь реальных слотов.
    with ThreadPoolExecutor(max_workers=10) as pool:
        assert sum(pool.map(claim, ids)) == 7
    # Повторная доставка не создаёт ни восьмой слот, ни вторую попытку.
    with ThreadPoolExecutor(max_workers=10) as pool:
        assert sum(pool.map(claim, ids + ids)) == 0
    with sessions() as session:
        assert session.scalar(select(func.sum(OrderVideo.attempts))) == 7
        assert (
            session.scalar(
                select(func.count())
                .select_from(OrderVideo)
                .where(OrderVideo.status == "submitting")
            )
            == 7
        )


def test_unknown_customer_and_admin_job_occupy_shared_capacity(
    database: tuple[sessionmaker[Session], list[uuid.UUID]],
) -> None:
    sessions, ids = database
    with sessions() as session:
        generation = session.get(OrderVideo, ids[0])
        assert generation is not None
        generation.status = "submission_unknown"
        session.add(
            TemplateRun(
                prompt="p",
                duration_s=10,
                provider="test",
                model="test",
                resolution="720p",
                status="running",
                frame_s3_key="test.jpg",
            )
        )
        session.commit()
    with sessions() as session:
        candidate = session.get(OrderVideo, ids[1])
        assert candidate is not None
        assert not _claim_submission(OrderVideoRepository(session), candidate, 2)
        # Redis не участвует в учёте занятых слотов: потеря брокера их не освобождает.
        assert candidate.status == "queued"


def test_concurrent_admin_duplicate_requests_queue_exactly_one_run(
    database: tuple[sessionmaker[Session], list[uuid.UUID]],
) -> None:
    from app.application.admin.service import create_run

    sessions, _ = database
    request_id = uuid.uuid4()
    with sessions() as session:
        product = session.query(Product).one()
        draft = Template(
            slug="concurrency-draft",
            title="Черновик",
            description="Описание",
            prompt="p {{duration:10}}",
            duration_s=product.duration_s,
            price_kopecks=10000,
            generation_config=product.generation_config,
            # Необязательное фото: прогон без фото проверяет именно дедупликацию запроса.
            fields=[
                {"type": "photo", "key": "photo", "label": "Фото", "count": 1, "required": False}
            ],
            sample_inputs={},
        )
        session.add(draft)
        session.commit()
        template_id = draft.id

    def create(_: int) -> uuid.UUID:
        with sessions() as session:
            return create_run(
                SqlAdminRepository(session),
                template_id=template_id,
                photo_inputs={},
                draft=None,
                user_id=None,
                request_id=request_id,
                model_catalog=video_models,
                settings=get_settings(),
            ).id

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(create, range(8)))
    assert ids == [request_id] * 8
    with sessions() as session:
        assert session.query(TemplateRun).count() == 1
        run = session.get(TemplateRun, request_id)
        assert run.status == "queued"
        assert run.recipe_snapshot["photos"] == []


def test_concurrent_multi_photo_checkout_has_stable_locks_and_ordered_dedup(database):
    from app.application.orders.service import Viewer, place_order
    from app.application.retention.service import purge_orders
    from app.infrastructure.config import get_settings
    from app.infrastructure.persistence.models import OrderPhoto, PaymentAttempt
    from tests.fakes import FakeProvider

    provider = FakeProvider()

    sessions, _ = database
    with sessions() as session:
        user = session.query(User).one()
        product = session.query(Product).one()
        photos = session.scalars(select(Photo).order_by(Photo.id).limit(2)).all()
        for photo in photos:
            photo.user_id = user.id
        product.price_kopecks = 10000
        product.fields = [{"type": "photo", "key": "sources", "label": "Sources", "count": 2}]
        product.generation_config = {
            "model": "stub/video",
            "resolution": "720p",
            "image_mode": "references",
        }
        user_id, slug, identifiers = user.id, product.slug, [p.id for p in photos]
        session.commit()

    def checkout(index):
        with sessions() as session:
            purge_orders(RetentionRepository(session), lambda _: None)
            ordered = identifiers if index % 2 else identifiers[::-1]
            return place_order(
                SqlOrdersRepository(session),
                provider,
                Viewer(user_id, None),
                product_slug=slug,
                gift=None,
                photo_inputs={"sources": ordered},
                model_catalog=video_models,
                settings=get_settings(),
            ).order.id

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(checkout, range(40)))
    assert len(set(results)) == 2
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(PaymentAttempt)) == 2
        assert len(provider.payments) == 2
        assert session.scalar(select(func.count()).select_from(OrderPhoto)) == 4
        for identifier in set(results):
            order = session.get(Order, identifier)
            links = session.scalars(
                select(OrderPhoto)
                .where(OrderPhoto.order_id == identifier)
                .order_by(OrderPhoto.position)
            ).all()
            assert [
                [link.field_key, str(link.photo_id)] for link in links
            ] == order.recipe_snapshot["photos"]


def test_concurrent_confirmations_share_one_normalized_photo(database):
    import io

    from PIL import Image

    from app.application.photos.service import submit_upload
    from app.application.photos.uploads import upload_key
    from app.infrastructure.photos.processor import ImmediatePhotoProcessor
    from app.infrastructure.photos.repo import SqlPhotoRepo
    from app.infrastructure.photos.s3 import MemoryStorage

    sessions, _ = database
    storage = MemoryStorage()
    upload_id = uuid.uuid4()
    output = io.BytesIO()
    Image.new("RGB", (800, 600), "red").save(output, "JPEG")
    storage.put(upload_key(upload_id), output.getvalue(), "image/jpeg")
    with sessions() as session:
        user_id = session.scalar(select(User.id))

    def confirm(_):
        with sessions() as session:
            return submit_upload(
                SqlPhotoRepo(session),
                storage,
                upload_id,
                user_id,
                None,
                settings=get_settings(),
                processor=ImmediatePhotoProcessor(),
            ).photo.id

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(confirm, range(16))) == [upload_id] * 16
    with sessions() as session:
        assert (
            session.scalar(select(func.count()).select_from(Photo).where(Photo.id == upload_id))
            == 1
        )
    assert not storage.exists(upload_key(upload_id))
