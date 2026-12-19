"""Тесты бесплатного мини-разбора: водяной знак, API, лимиты (устройство, лицо SFace, IP, бюджет)."""

import io
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.application.config import AppConfig, Environment
from app.application.razbor import free_preview as fp
from app.application.razbor.service import Analysis, DrawJob, Drawn
from app.infrastructure.auth.sessions import MemorySessionStore, get_admin_session_store
from app.infrastructure.config import get_settings
from app.infrastructure.persistence.deps import get_session
from app.domain.photos.entities import Photo as PhotoRecord
from app.infrastructure.persistence.models import FreePreview, Photo
from app.infrastructure.persistence.session import Base
from app.infrastructure.photos.repo import SqlPhotoRepo
from app.infrastructure.photos.s3 import MemoryStorage
from app.infrastructure.razbor.preview_runner import ImmediateFreePreviewProcessor
from app.infrastructure.razbor.watermark import apply_preview_watermark
from main import create_app


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s


@pytest.fixture
def storage() -> MemoryStorage:
    return MemoryStorage()


@pytest.fixture
def app(
    session: Session, storage: MemoryStorage, monkeypatch: pytest.MonkeyPatch
) -> FastAPI:
    monkeypatch.setattr(get_settings(), "admin_login", "admin")
    monkeypatch.setattr(get_settings(), "admin_password", SecretStr("s3cret-pass"))
    test_app = create_app()
    store = MemorySessionStore()
    test_app.dependency_overrides[get_session] = lambda: session
    test_app.dependency_overrides[deps.get_storage] = lambda: storage
    test_app.dependency_overrides[deps.get_photo_repo] = lambda: SqlPhotoRepo(session)
    test_app.dependency_overrides[get_admin_session_store] = lambda: store
    test_app.dependency_overrides[deps.get_free_preview_processor] = (
        lambda: ImmediateFreePreviewProcessor(session, storage, get_settings())
    )
    return test_app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def _sample_jpeg(color: tuple[int, int, int] = (180, 140, 120)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (640, 800), color).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _upload_photo(client: TestClient, storage: MemoryStorage) -> str:
    form = client.post("/api/photos/uploads")
    assert form.status_code == 201
    upload_id = form.json()["upload_id"]
    storage.put(f"uploads/{upload_id}", _sample_jpeg(), "image/jpeg")
    confirmed = client.post("/api/photos", json={"upload_id": upload_id})
    assert confirmed.status_code == 201
    assert confirmed.json()["status"] == "checked"
    return str(confirmed.json()["id"])


def test_watermark_modifies_image_and_keeps_size() -> None:
    raw = _sample_jpeg((110, 130, 150))
    wm = apply_preview_watermark(raw)
    assert wm != raw
    with Image.open(io.BytesIO(raw)) as a, Image.open(io.BytesIO(wm)) as b:
        assert a.size == b.size
        assert b.format == "JPEG"
        assert a.tobytes() != b.tobytes()


def test_free_preview_happy_path_and_idempotency(
    client: TestClient, storage: MemoryStorage
) -> None:
    photo_id = _upload_photo(client, storage)

    res = client.post(f"/api/photos/{photo_id}/free-preview")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "succeeded"
    assert body["limit_reason"] is None
    assert body["result"]["face_shape_name"] == "Овальная"
    assert body["result"]["color_type_name"] == "Мягкая осень"
    assert len(body["result"]["palette"]) >= 4
    assert body["result"]["look"]["cut_name"]
    assert body["result"]["image_url"] == f"/api/photos/{photo_id}/free-preview/image"
    assert fp.DEVICE_COOKIE in client.cookies

    # Повторный запрос для того же фото идемпотентен.
    again = client.post(f"/api/photos/{photo_id}/free-preview")
    assert again.status_code == 200
    assert again.json()["id"] == body["id"]
    assert again.json()["status"] == "succeeded"

    # GET статуса и картинки работают для владельца черновика.
    fetched = client.get(f"/api/photos/{photo_id}/free-preview")
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "succeeded"

    img = client.get(f"/api/photos/{photo_id}/free-preview/image", follow_redirects=False)
    assert img.status_code == 302
    assert "look_wm.jpg" in img.headers["location"]

    # Воронка зафиксировала старт и готовность.
    client.post("/api/admin/login", json={"login": "admin", "password": "s3cret-pass"})
    stats = client.get("/api/admin/funnel", params={"period": "all"}).json()
    assert stats["free_preview_started"] == 1
    assert stats["free_preview_ready"] == 1


def test_free_preview_device_limit(client: TestClient, storage: MemoryStorage) -> None:
    first_photo = _upload_photo(client, storage)
    r1 = client.post(f"/api/photos/{first_photo}/free-preview")
    assert r1.status_code == 200
    assert r1.json()["status"] == "succeeded"

    # Второе фото на том же устройстве (cookie vg_fp_dev) спокойно получает limited, без 500.
    second_photo = _upload_photo(client, storage)
    r2 = client.post(f"/api/photos/{second_photo}/free-preview")
    assert r2.status_code == 200
    assert r2.json()["status"] == "limited"
    assert r2.json()["limit_reason"] == fp.LIMIT_DEVICE


def test_free_preview_daily_budget_limit(
    app: FastAPI, client: TestClient, storage: MemoryStorage
) -> None:
    # Дневной бюджет 2 ₽ (200 копеек) при стоимости пробы 270 копеек: первая же проба упирается в потолок.
    tight = AppConfig(
        environment=Environment.TEST,
        free_preview_daily_budget_rub=2,
        free_preview_cost_kopecks=270,
    )
    app.dependency_overrides[deps.get_settings] = lambda: tight
    photo_id = _upload_photo(client, storage)
    res = client.post(f"/api/photos/{photo_id}/free-preview")
    assert res.status_code == 200
    assert res.json()["status"] == "limited"
    assert res.json()["limit_reason"] == fp.LIMIT_DAILY_BUDGET


def test_free_preview_ip_daily_limit(
    app: FastAPI, client: TestClient, storage: MemoryStorage, session: Session
) -> None:
    tight = AppConfig(
        environment=Environment.TEST,
        free_preview_ip_per_day=1,
        free_preview_daily_budget_rub=200,
    )
    app.dependency_overrides[deps.get_settings] = lambda: tight
    app.dependency_overrides[deps.get_free_preview_processor] = (
        lambda: ImmediateFreePreviewProcessor(session, storage, tight)
    )

    p1 = _upload_photo(client, storage)
    r1 = client.post(f"/api/photos/{p1}/free-preview")
    assert r1.status_code == 200
    assert r1.json()["status"] == "succeeded"

    # Стираем device cookie, имитируя инкогнито с того же IP.
    client.cookies.delete(fp.DEVICE_COOKIE)
    p2 = _upload_photo(client, storage)
    r2 = client.post(f"/api/photos/{p2}/free-preview")
    assert r2.status_code == 200
    assert r2.json()["status"] == "limited"
    assert r2.json()["limit_reason"] == fp.LIMIT_IP


def test_free_preview_duplicate_face_sface_skips_paid_calls(
    session: Session, storage: MemoryStorage
) -> None:
    settings = AppConfig(environment=Environment.TEST, free_preview_face_similarity=0.6)
    now = datetime.now(UTC)

    p1 = Photo(
        id=uuid.uuid4(),
        draft_token_hash="d1",
        s3_key="photos/p1.jpg",
        status="checked",
        created_at=now,
        expires_at=now,
    )
    p2 = Photo(
        id=uuid.uuid4(),
        draft_token_hash="d2",
        s3_key="photos/p2.jpg",
        status="checked",
        created_at=now,
        expires_at=now,
    )
    session.add_all([p1, p2])
    session.commit()
    storage.put("photos/p1.jpg", _sample_jpeg((150, 120, 110)), "image/jpeg")
    storage.put("photos/p2.jpg", _sample_jpeg((155, 125, 115)), "image/jpeg")

    # Предыдущий успешный мини-разбор с вектором лица.
    prev = FreePreview(
        id=uuid.uuid4(),
        photo_id=p1.id,
        draft_token_hash="d1",
        visitor_hash="v1",
        device_hash="dev1",
        ip_hash="ip1",
        day="2026-12-17",
        status=fp.STATUS_SUCCEEDED,
        face_embedding=[1.0, 0.0, 0.0, 0.0],
        cost_kopecks=270,
        created_at=now,
        finished_at=now,
    )
    cur = FreePreview(
        id=uuid.uuid4(),
        photo_id=p2.id,
        draft_token_hash="d2",
        visitor_hash="v2",
        device_hash="dev2",
        ip_hash="ip2",
        day="2026-12-17",
        status=fp.STATUS_QUEUED,
        cost_kopecks=270,
        created_at=now,
    )
    session.add_all([prev, cur])
    session.commit()

    called = {"analyze": 0, "draw": 0}

    def fake_analyze(_data: bytes) -> Analysis:
        called["analyze"] += 1
        return Analysis(report={}, jobs=[DrawJob("studio_1", "p")], cost_kopecks=70)

    def fake_draw(_photo: bytes, _prompt: str) -> Drawn:
        called["draw"] += 1
        return Drawn(_sample_jpeg(), 200)

    ok = fp.execute_preview(
        session,
        cur.id,
        storage=storage,
        analyze_fn=fake_analyze,
        draw_fn=fake_draw,
        # Очень похожий вектор (косинус ~0.99 >= 0.6).
        face_vec_fn=lambda _b: [0.99, 0.1, 0.0, 0.0],
        watermark_fn=apply_preview_watermark,
        settings=settings,
        now=now,
    )
    assert ok is False
    session.refresh(cur)
    assert cur.status == fp.STATUS_LIMITED
    assert cur.limit_reason == fp.LIMIT_FACE_DUPLICATE
    assert cur.cost_kopecks == 0
    # Платные функции анализа и рисования НЕ вызывались.
    assert called == {"analyze": 0, "draw": 0}


def test_watermark_default_text_is_short_domain() -> None:
    from app.infrastructure.razbor.watermark import DEFAULT_TEXT

    assert DEFAULT_TEXT == "myfacestyle.ru"


def test_photo_reject_ru_labels() -> None:
    from app.infrastructure.alerts import photo_reject_ru

    assert photo_reject_ru("no_face") == "лицо не найдено"
    assert photo_reject_ru("many_faces") == "в кадре больше одного лица"
    assert photo_reject_ru("blur") == "фото смазано"
    assert photo_reject_ru("photo_too_small") == "фото слишком маленькое"
    assert photo_reject_ru("custom_err") == "код custom_err"


def test_free_preview_alerts_and_daily_summary(
    session: Session, storage: MemoryStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.infrastructure import alerts as alerts_mod
    from app.infrastructure.celery_app import celery_app

    sent: list[tuple[str, str | None, int, bool]] = []

    def fake_safe_alert(
        text: str,
        *,
        dedupe: str | None = None,
        cooldown: int = alerts_mod.COOLDOWN_SECONDS,
        wait: bool = False,
    ) -> None:
        sent.append((text, dedupe, cooldown, wait))

    monkeypatch.setattr(fp, "safe_alert", fake_safe_alert)

    # 1. Расписание Celery beat на 21:00 МСК (18:00 UTC).
    sched = celery_app.conf.beat_schedule["daily-funnel-summary"]
    assert sched["task"] == "videograph.send_daily_funnel_summary"
    assert 18 in sched["schedule"].hour and 0 in sched["schedule"].minute

    # 2. Готовый мини-разбор шлёт короткий мгновенный алерт.
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    def make_photo(tok: str) -> PhotoRecord:
        pid = uuid.uuid4()
        key = f"photos/{pid}.jpg"
        storage.put(key, _sample_jpeg(), "image/jpeg")
        p = Photo(
            id=pid,
            s3_key=key,
            draft_token_hash=f"hash-{tok}",
            status="checked",
            created_at=now,
            expires_at=now,
        )
        session.add(p)
        session.commit()
        return PhotoRecord(
            id=p.id,
            s3_key=p.s3_key,
            draft_token_hash=p.draft_token_hash,
            status=p.status,
            created_at=now,
            expires_at=now,
        )
    photo = make_photo("tok-a")
    settings = AppConfig(free_preview_daily_budget_rub=200)
    row, _ = fp.request_preview(
        session,
        photo=photo,
        visitor_hash="v-a",
        device_hash="dev-a",
        ip_hash="ip-a",
        settings=settings,
        now=now,
    )
    ok = fp.execute_preview(
        session,
        row.id,
        storage=storage,
        analyze_fn=lambda _b: Analysis(
            report={
                "face_shape": {"name": "Овальная", "note": "Баланс"},
                "color_type": {"name": "Мягкая осень", "signs": "Тёплый"},
                "palette": [{"name": "Персик", "hex": "#E8B49A"}],
                "looks": [{"id": "studio_1", "cut_name": "Каре"}],
            },
            jobs=[DrawJob("studio_1", "p")],
            cost_kopecks=70,
        ),
        draw_fn=lambda _p, _pr: Drawn(_sample_jpeg(), 200),
        face_vec_fn=lambda _b: [1.0, 0.0],
        watermark_fn=apply_preview_watermark,
        settings=settings,
        now=now,
    )
    assert ok is True
    assert any(
        "Готов бесплатный мини-разбор" in m and "Овальная" in m and w is True
        for m, _, _, w in sent
    )

    # 3. Исчерпание дневного лимита шлёт мгновенный алерт с cooldown=86400.
    photo2 = make_photo("tok-b")
    tight = AppConfig(free_preview_daily_budget_rub=1, free_preview_cost_kopecks=270)
    row2, should_run = fp.request_preview(
        session,
        photo=photo2,
        visitor_hash="v-b",
        device_hash="dev-b",
        ip_hash="ip-b",
        settings=tight,
        now=now,
    )
    assert should_run is False
    assert row2.limit_reason == fp.LIMIT_DAILY_BUDGET
    assert any(
        "Дневной лимит бесплатных проб" in m and cd == 86400 for m, _, cd, _ in sent
    )

    # 4. Вечерняя сводка собирает цифры и причины лимитов.
    summary = alerts_mod.daily_funnel_summary_text(session, now=now, budget_rub=200)
    assert "Мини-разборы: запущено 1, готово 1" in summary
    assert "дневной лимит: 1" in summary
    assert "Потрачено на пробы: 2.7 ₽ из 200 ₽" in summary


def test_free_preview_commits_text_before_draw_and_exposes_running_result(
    session: Session, storage: MemoryStorage, client: TestClient
) -> None:
    """После завершения analyze текст и палитра коммитятся в БД до draw и видны через GET в статусе running."""
    photo_id = _upload_photo(client, storage)
    photo_uuid = uuid.UUID(photo_id)
    photo_row = session.get(Photo, photo_uuid)
    assert photo_row is not None

    row = FreePreview(
        id=uuid.uuid4(),
        photo_id=photo_uuid,
        draft_token_hash=photo_row.draft_token_hash,
        visitor_hash=fp.hash_value("v-progressive"),
        device_hash=fp.hash_value("d-progressive"),
        ip_hash=fp.hash_value("127.0.0.1"),
        day="2026-12-18",
        status=fp.STATUS_QUEUED,
        cost_kopecks=270,
        created_at=datetime.now(UTC),
    )
    session.add(row)
    session.commit()

    def fake_analyze(_: bytes) -> Analysis:
        return Analysis(
            report={
                "face_shape": {"name": "Прямоугольник", "signs": "Вытянутые пропорции и чёткая линия скул."},
                "color_type": {
                    "name": "Светлая весна",
                    "signs": "Тёплый светлый подтон и мягкий контраст.",
                    "palette": [
                        {"name_ru": "Персиковый", "hex": "#f4b99d"},
                        {"name_ru": "Тёплый беж", "hex": "#e8d5c4"},
                    ],
                },
                "summary": "Мягкий объём у лица сбалансирует пропорции.",
                "looks": [
                    {
                        "cut": {"name": "Каскад с мягкой чёлкой", "description": "Добавляет ширину в зоне скул."},
                        "shade": {"name": "Тёплый пшеничный", "hex": "#d9b382"},
                        "technique": {"name": "Мягкий балаяж"},
                    }
                ],
            },
            jobs=[DrawJob(key="look_1", prompt="hairstyle prompt")],
            cost_kopecks=50,
        )

    observed_during_draw: dict[str, object] = {}

    def fake_draw(_: bytes, __: str) -> Drawn:
        # В момент рисования картинки клиент опрашивает GET /free-preview и уже получает текст!
        res = client.get(f"/api/photos/{photo_id}/free-preview")
        assert res.status_code == 200
        observed_during_draw["api"] = res.json()
        db_row = session.get(FreePreview, row.id)
        assert db_row is not None
        observed_during_draw["db_status"] = db_row.status
        observed_during_draw["db_image_key"] = db_row.image_key
        return Drawn(data=_sample_jpeg((200, 170, 150)), cost_kopecks=220)

    ok = fp.execute_preview(
        session,
        row.id,
        storage=storage,
        analyze_fn=fake_analyze,
        draw_fn=fake_draw,
        face_vec_fn=lambda _: None,
        watermark_fn=apply_preview_watermark,
        settings=AppConfig(environment=Environment.TEST),
    )
    assert ok is True

    during = observed_during_draw["api"]
    assert isinstance(during, dict)
    assert during["status"] == "running"
    assert observed_during_draw["db_status"] == "running"
    assert observed_during_draw["db_image_key"] is None
    assert during["result"] is not None
    assert during["result"]["face_shape_name"] == "Прямоугольник"
    assert during["result"]["color_type_name"] == "Светлая весна"
    assert len(during["result"]["palette"]) == 2
    assert during["result"]["look"]["cut_name"] == "Каскад с мягкой чёлкой"
    assert during["result"]["image_url"] is None

    # После завершения рисования отдаётся готовый статус и URL картинки.
    after = client.get(f"/api/photos/{photo_id}/free-preview")
    assert after.status_code == 200
    body = after.json()
    assert body["status"] == "succeeded"
    assert body["result"]["image_url"] == f"/api/photos/{photo_id}/free-preview/image"


def test_stale_running_without_report_expires_to_failed_and_unblocks_device(
    session: Session, storage: MemoryStorage, client: TestClient
) -> None:
    """Зависшая >5 мин запись без текста переводится в failed и не сжигает попытку устройства."""
    photo_id_1 = _upload_photo(client, storage)
    photo_row_1 = session.get(Photo, uuid.UUID(photo_id_1))
    assert photo_row_1 is not None

    dev_token = "device-token-stale-1234567890"
    client.cookies.set(fp.DEVICE_COOKIE, dev_token)
    stale_time = datetime.now(UTC) - timedelta(seconds=fp.STALE_PREVIEW_SECONDS + 30)
    stale = FreePreview(
        id=uuid.uuid4(),
        photo_id=photo_row_1.id,
        draft_token_hash=photo_row_1.draft_token_hash,
        visitor_hash=fp.hash_value("v-stale"),
        device_hash=fp.hash_value(dev_token),
        ip_hash=fp.hash_value("127.0.0.1"),
        day="2026-12-18",
        status=fp.STATUS_RUNNING,
        cost_kopecks=270,
        created_at=stale_time,
    )
    session.add(stale)
    session.commit()

    # GET /free-preview закрывает зависшую запись в failed без списания стоимости.
    res = client.get(f"/api/photos/{photo_id_1}/free-preview")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "failed"
    assert body["error_code"] == "preview_timeout"
    assert body["result"] is None
    session.refresh(stale)
    assert stale.cost_kopecks == 0

    # Новое фото с тем же устройством не упирается в device_limit.
    photo_id_2 = _upload_photo(client, storage)
    res2 = client.post(f"/api/photos/{photo_id_2}/free-preview")
    assert res2.status_code == 200
    assert res2.json()["status"] == "succeeded"


def test_stale_running_with_report_expires_to_succeeded_keeping_text(
    session: Session, storage: MemoryStorage, client: TestClient
) -> None:
    """Если текст уже есть, а картинка зависла >5 мин — отдаём succeeded без картинки, текст не теряется."""
    photo_id = _upload_photo(client, storage)
    photo_row = session.get(Photo, uuid.UUID(photo_id))
    assert photo_row is not None

    stale_time = datetime.now(UTC) - timedelta(seconds=fp.STALE_PREVIEW_SECONDS + 15)
    stale = FreePreview(
        id=uuid.uuid4(),
        photo_id=photo_row.id,
        draft_token_hash=photo_row.draft_token_hash,
        visitor_hash=fp.hash_value("v-stale-text"),
        device_hash=fp.hash_value("d-stale-text-1234567890"),
        ip_hash=fp.hash_value("127.0.0.1"),
        day="2026-12-18",
        status=fp.STATUS_RUNNING,
        report={
            "face_shape_name": "Овальная",
            "face_shape_note": "Сбалансированные пропорции",
            "color_type_name": "Мягкая осень",
            "color_type_signs": "Тёплый подтон",
            "summary": "Идут мягкие слои",
            "palette": [{"name": "Персик", "hex": "#E8B49A"}],
            "look": {"cut_name": "Каскад", "cut_description": "Объём у скул", "shade_name": "Карамель"},
        },
        cost_kopecks=70,
        created_at=stale_time,
    )
    session.add(stale)
    session.commit()

    res = client.get(f"/api/photos/{photo_id}/free-preview")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "succeeded"
    assert body["result"]["face_shape_name"] == "Овальная"
    assert body["result"]["color_type_name"] == "Мягкая осень"
    assert body["result"]["image_url"] is None


def test_draw_failure_preserves_text_and_analyze_cost(
    session: Session, storage: MemoryStorage, client: TestClient
) -> None:
    """Падение draw после успешного analyze сохраняет текст, статус succeeded (без фото) и цену анализа."""
    photo_id = _upload_photo(client, storage)
    photo_uuid = uuid.UUID(photo_id)
    photo_row = session.get(Photo, photo_uuid)
    assert photo_row is not None

    row = FreePreview(
        id=uuid.uuid4(),
        photo_id=photo_uuid,
        draft_token_hash=photo_row.draft_token_hash,
        visitor_hash=fp.hash_value("v-draw-fail"),
        device_hash=fp.hash_value("d-draw-fail-1234567890"),
        ip_hash=fp.hash_value("127.0.0.1"),
        day="2026-12-18",
        status=fp.STATUS_QUEUED,
        cost_kopecks=270,
        created_at=datetime.now(UTC),
    )
    session.add(row)
    session.commit()

    def fake_analyze(_: bytes) -> Analysis:
        return Analysis(
            report={
                "face_shape": {"name": "Квадрат", "signs": "Чёткая линия скул"},
                "color_type": {
                    "name": "Тёплая весна",
                    "signs": "Светлый тёплый подтон",
                    "palette": [{"name_ru": "Персиковый", "hex": "#f4b99d"}],
                },
                "summary": "Мягкие линии у лица",
                "looks": [{"cut": {"name": "Мягкий каскад"}, "shade": {"name": "Мёд"}}],
            },
            jobs=[DrawJob(key="look_1", prompt="hairstyle")],
            cost_kopecks=70,
        )

    def broken_draw(_: bytes, __: str) -> Drawn:
        raise RuntimeError("routerai timeout")

    ok = fp.execute_preview(
        session,
        row.id,
        storage=storage,
        analyze_fn=fake_analyze,
        draw_fn=broken_draw,
        face_vec_fn=lambda _: None,
        watermark_fn=apply_preview_watermark,
        settings=AppConfig(environment=Environment.TEST),
    )
    assert ok is True

    session.refresh(row)
    assert row.status == fp.STATUS_SUCCEEDED
    assert row.image_key is None
    assert row.error_code == "draw_failed"
    assert row.cost_kopecks == 70

    # Через API человек получает текст и палитру без битой картинки.
    res = client.get(f"/api/photos/{photo_id}/free-preview")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "succeeded"
    assert body["result"]["face_shape_name"] == "Квадрат"
    assert body["result"]["color_type_name"] == "Тёплая весна"
    assert body["result"]["image_url"] is None

    # Повторный POST для того же photo_id (например, после перезагрузки страницы) возвращает готовый текст, а не limited.
    again = client.post(f"/api/photos/{photo_id}/free-preview")
    assert again.status_code == 200
    assert again.json()["status"] == "succeeded"
    assert again.json()["result"]["face_shape_name"] == "Квадрат"
