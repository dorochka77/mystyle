import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.photos.routes import get_photo_repo
from app.domain.photos.drafts import DRAFT_COOKIE
from app.domain.photos.validation import (
    MAX_UPLOAD_BYTES,
    PhotoError,
    PhotoRejectedError,
    normalize,
)
from app.infrastructure.persistence.models import Photo
from app.infrastructure.photos.s3 import MemoryStorage, get_storage
from main import create_app


def img_bytes(
    size: tuple[int, int] = (900, 1200),
    fmt: str = "JPEG",
    mode: str = "RGB",
    exif: Image.Exif | None = None,
) -> bytes:
    im = Image.new(mode, size, "red" if mode == "RGB" else 1)
    buf = io.BytesIO()
    kwargs = {"exif": exif} if exif is not None else {}
    im.save(buf, fmt, **kwargs)
    return buf.getvalue()


def rejected(data: bytes) -> PhotoError:
    with pytest.raises(PhotoRejectedError) as e:
        normalize(data)
    return e.value.code


# --- проверка файла ---


def test_jpeg_is_normalized_and_exif_stripped() -> None:
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    out = normalize(img_bytes(exif=exif))
    assert (out.width, out.height) == (900, 1200)
    im = Image.open(io.BytesIO(out.jpeg))
    assert im.format == "JPEG"
    assert len(im.getexif()) == 0
    assert b"SecretCam" not in out.jpeg


def test_exif_orientation_is_applied() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # повернуть на 90°
    out = normalize(img_bytes((1200, 900), exif=exif))
    assert (out.width, out.height) == (900, 1200)


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_png_and_webp_accepted(fmt: str) -> None:
    assert normalize(img_bytes(fmt=fmt)).width == 900


def test_transparent_png_becomes_rgb_jpeg() -> None:
    out = normalize(img_bytes(fmt="PNG", mode="RGBA"))
    assert Image.open(io.BytesIO(out.jpeg)).mode == "RGB"


def test_large_photo_is_downscaled() -> None:
    out = normalize(img_bytes((3000, 4000)))
    assert max(out.width, out.height) == 2048


def test_empty_rejected() -> None:
    assert rejected(b"") is PhotoError.EMPTY


def test_oversized_file_rejected() -> None:
    assert rejected(b"\xff\xd8\xff" + b"0" * MAX_UPLOAD_BYTES) is PhotoError.TOO_BIG_FILE


def test_garbage_and_fake_extension_rejected() -> None:
    assert rejected(b"<?php echo 1; ?>" * 10) is PhotoError.UNSUPPORTED
    assert rejected(b"GIF89a" + b"0" * 100) is PhotoError.UNSUPPORTED


def test_iphone_heic_becomes_jpeg() -> None:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (800, 1000), (200, 120, 90)).save(buf, "HEIF")
    out = normalize(buf.getvalue())
    assert out.jpeg[:3] == b"\xff\xd8\xff"
    assert (out.width, out.height) == (800, 1000)


def test_iphone_hdr_jpeg_is_accepted() -> None:
    # iPhone отдаёт фото как JPEG с картой HDR (Pillow видит его как MPO).
    main = Image.new("RGB", (800, 1000), (200, 120, 90))
    buf = io.BytesIO()
    main.save(buf, "MPO", save_all=True, append_images=[Image.new("RGB", (400, 500))])
    out = normalize(buf.getvalue())
    assert (out.width, out.height) == (800, 1000)
    assert Image.open(io.BytesIO(out.jpeg)).format == "JPEG"


def test_iphone16_heic_brands_are_heif() -> None:
    from app.domain.photos.validation import sniff

    # Основная метка не из короткого списка, HEIC видно по совместимым меткам.
    head = b"\x00\x00\x00\x24ftypMiHE\x00\x00\x00\x00MiHEMiPrmiafheictmap"
    assert sniff(head + b"0" * 100) == "HEIF"
    assert sniff(b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isomavc1" + b"0" * 100) is None


def test_broken_heic_is_broken() -> None:
    assert rejected(b"\x00\x00\x00\x18ftypheic" + b"0" * 100) is PhotoError.BROKEN


def test_truncated_jpeg_is_broken() -> None:
    assert rejected(img_bytes()[:200]) is PhotoError.BROKEN


def test_decompression_bomb_rejected() -> None:
    bomb = img_bytes((8000, 8000), fmt="PNG", mode="1")  # 64 Мп, файл весит килобайты
    assert len(bomb) < 100_000
    assert rejected(bomb) is PhotoError.TOO_MANY_PIXELS


def test_too_small_and_bad_aspect_rejected() -> None:
    assert rejected(img_bytes((400, 600))) is PhotoError.TOO_SMALL
    assert rejected(img_bytes((600, 2400))) is PhotoError.BAD_ASPECT


# --- API ---


class FakePhotoRepo:
    def lock_upload(self, upload_id: uuid.UUID) -> None:
        pass

    def commit(self) -> None:
        pass

    def __init__(self) -> None:
        self.items: dict[uuid.UUID, Photo] = {}

    def add(self, photo: Photo) -> Photo:
        self.items[photo.id] = photo
        return photo

    def get(self, photo_id: uuid.UUID) -> Photo | None:
        return self.items.get(photo_id)


def make_app(repo: "FakePhotoRepo", storage: MemoryStorage):  # type: ignore[no-untyped-def]
    app = create_app()
    app.dependency_overrides[get_photo_repo] = lambda: repo
    app.dependency_overrides[get_storage] = lambda: storage
    return app


@pytest.fixture
def env() -> tuple[TestClient, FakePhotoRepo, MemoryStorage]:
    repo, storage = FakePhotoRepo(), MemoryStorage()
    return TestClient(make_app(repo, storage)), repo, storage


def upload(c: TestClient, data: bytes, name: str = "me.jpg", ctype: str = "image/jpeg"):  # type: ignore[no-untyped-def]
    """Как браузер: форма от API, файл прямо в S3, затем подтверждение."""
    form = c.post("/api/photos/uploads")
    assert form.status_code == 201, form.text
    storage = c.app.dependency_overrides[get_storage]()  # type: ignore[attr-defined]
    storage.put(form.json()["fields"]["key"], data, ctype)
    return c.post("/api/photos", json={"upload_id": form.json()["upload_id"]})


def test_upload_stores_clean_jpeg_and_sets_cookie(env) -> None:  # type: ignore[no-untyped-def]
    c, repo, storage = env
    r = upload(c, img_bytes(fmt="PNG"), name="x.png", ctype="image/png")
    assert r.status_code == 201
    body = r.json()
    assert body["width"] == 900
    set_cookie = r.headers["set-cookie"].lower()
    assert DRAFT_COOKIE in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    photo = repo.items[uuid.UUID(body["id"])]
    assert photo.draft_token_hash != c.cookies[DRAFT_COOKIE]  # в базе только хэш
    data, ctype = storage.objects[photo.s3_key]
    assert ctype == "image/jpeg"
    assert data[:3] == b"\xff\xd8\xff"


def test_cookie_is_secure_only_over_https() -> None:
    app = make_app(FakePhotoRepo(), MemoryStorage())
    plain = upload(TestClient(app), img_bytes())
    assert "secure" not in plain.headers["set-cookie"].lower()
    tls = TestClient(app, base_url="https://testserver")
    r = upload(tls, img_bytes())
    assert "secure" in r.headers["set-cookie"].lower()


def test_same_draft_reused_for_second_upload(env) -> None:  # type: ignore[no-untyped-def]
    c, repo, _ = env
    upload(c, img_bytes())
    first = c.cookies[DRAFT_COOKIE]
    upload(c, img_bytes())
    assert c.cookies[DRAFT_COOKIE] == first
    assert len({p.draft_token_hash for p in repo.items.values()}) == 1


def test_owner_gets_image_others_get_404(env) -> None:  # type: ignore[no-untyped-def]
    c, _, _ = env
    pid = upload(c, img_bytes()).json()["id"]
    own = c.get(f"/api/photos/{pid}/image", follow_redirects=False)
    # Байты отдаёт S3 по подписанной ссылке, API только проверяет владельца.
    assert own.status_code == 302
    assert own.headers["location"] == f"https://s3.test/photos/{pid}.jpg"
    assert "no-store" in own.headers["cache-control"]
    assert c.get(f"/api/photos/{pid}").json()["id"] == pid

    stranger = TestClient(c.app)
    assert stranger.get(f"/api/photos/{pid}/image").status_code == 404
    stranger.cookies.set(DRAFT_COOKIE, "x" * 43)
    assert stranger.get(f"/api/photos/{pid}/image").status_code == 404
    assert c.get(f"/api/photos/{uuid.uuid4()}").status_code == 404


def test_expired_photo_is_404(env) -> None:  # type: ignore[no-untyped-def]
    c, repo, _ = env
    pid = upload(c, img_bytes()).json()["id"]
    repo.items[uuid.UUID(pid)].expires_at = datetime.now(UTC) - timedelta(seconds=1)
    assert c.get(f"/api/photos/{pid}/image").status_code == 404


def test_rejections_return_codes_and_store_nothing(env) -> None:  # type: ignore[no-untyped-def]
    c, repo, storage = env
    r = upload(c, b"not an image at all", ctype="image/jpeg")
    assert r.status_code == 422
    assert r.json()["detail"] == "photo_unsupported_format"
    r = upload(c, b"\xff\xd8\xff" + b"0" * MAX_UPLOAD_BYTES)
    assert r.status_code == 413
    assert r.json()["detail"] == "photo_too_big"
    assert all(item.status == "failed" for item in repo.items.values())
    assert not storage.objects
    assert DRAFT_COOKIE in c.cookies  # anonymous owner exists before upload confirmation


def test_generic_upload_does_not_infer_face_constraints(env) -> None:  # type: ignore[no-untyped-def]
    c, repo, _ = env
    body = upload(c, img_bytes()).json()
    assert body["face"] is None
    assert body["crop"] is None
    assert repo.items[uuid.UUID(body["id"])].status == "checked"


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_generic_inputs_accept_nonportrait_images_without_face_detection(fmt: str) -> None:
    repo, storage = FakePhotoRepo(), MemoryStorage()
    c = TestClient(make_app(repo, storage))
    r = upload(c, img_bytes(size=(1200, 900), fmt=fmt))
    assert r.status_code == 201
    assert r.json()["face"] is None
    assert len(repo.items) == 1
    assert len(storage.objects) == 1


def test_generic_upload_preserves_geometry_without_editable_crop(env) -> None:  # type: ignore[no-untyped-def]
    c, _, _ = env
    body = upload(c, img_bytes(size=(1200, 900))).json()  # альбомное фото
    assert body["crop"] is None
    assert (body["width"], body["height"]) == (1200, 900)
    assert c.get(f"/api/photos/{body['id']}").json()["crop"] is None
    # Двигать кадр нельзя: такого запроса нет.
    assert c.put(f"/api/photos/{body['id']}/crop", json={"x": 0, "y": 0}).status_code in (404, 405)


def test_generic_frame_is_full_jpeg_for_owner_only(env) -> None:  # type: ignore[no-untyped-def]
    c, repo, storage = env
    pid = upload(c, img_bytes(size=(1200, 900))).json()["id"]
    r = c.get(f"/api/photos/{pid}/frame", follow_redirects=False)
    assert r.status_code == 302
    key = f"photos/{pid}.jpg"
    assert r.headers["location"] == f"https://s3.test/{key}"
    data, ctype = storage.objects[key]
    assert ctype == "image/jpeg"
    assert Image.open(io.BytesIO(data)).size == (1200, 900)
    stranger = TestClient(make_app(repo, storage))
    assert stranger.get(f"/api/photos/{pid}/frame").status_code == 404


def test_upload_goes_to_s3_and_confirmation_is_idempotent(env) -> None:  # type: ignore[no-untyped-def]
    c, repo, storage = env
    form = c.post("/api/photos/uploads").json()
    assert form["url"] == "https://s3.test/bucket"
    key = form["fields"]["key"]
    assert key == f"uploads/{form['upload_id']}"
    # Файла в S3 ещё нет — подтверждать нечего.
    r = c.post("/api/photos", json={"upload_id": form["upload_id"]})
    assert r.status_code == 422
    assert r.json()["detail"] == "photo_upload_missing"
    storage.put(key, img_bytes(), "image/jpeg")
    assert c.post("/api/photos", json={"upload_id": form["upload_id"]}).status_code == 201
    assert key not in storage.objects  # временный файл убран
    again = c.post("/api/photos", json={"upload_id": form["upload_id"]})
    assert again.status_code == 201
    assert again.json()["id"] == form["upload_id"]
    assert len(repo.items) == 1
    stranger = TestClient(c.app)
    assert stranger.post("/api/photos", json={"upload_id": form["upload_id"]}).status_code == 404


def test_ui_acceptance_jpegs_are_safe_synthetic_non_portrait_inputs() -> None:
    from pathlib import Path

    from app.domain.photos.validation import normalize

    directory = Path(__file__).parent / "fixtures"
    first = normalize((directory / "photo-a.jpg").read_bytes())
    second = normalize((directory / "photo-b.jpg").read_bytes())
    assert (first.width, first.height) == (800, 600)
    assert (second.width, second.height) == (600, 800)
    assert first.jpeg != second.jpeg


def test_confirmation_is_async_until_worker_finishes() -> None:
    from app.api.deps import get_photo_processor
    from app.application.photos.service import process_accepted_upload
    from app.infrastructure.config import get_settings

    class Deferred:
        def submit(self, upload_id, repo, storage, settings):  # type: ignore[no-untyped-def]
            del repo, storage, settings
            self.upload_id = upload_id

    repo, storage = FakePhotoRepo(), MemoryStorage()
    delayed = Deferred()
    app = make_app(repo, storage)
    app.dependency_overrides[get_photo_processor] = lambda: delayed
    client = TestClient(app)
    pending = upload(client, img_bytes())
    assert pending.status_code == 202
    body = pending.json()
    assert body["status"] == "processing"
    assert body["width"] is None
    photo_id = body["id"]
    assert client.get(f"/api/photos/{photo_id}/image").status_code == 404
    assert client.get(f"/api/photos/{photo_id}").json()["status"] == "processing"
    finished = process_accepted_upload(repo, storage, uuid.UUID(photo_id), settings=get_settings())
    assert finished is not None
    assert finished.status == "checked"
    ready = client.get(f"/api/photos/{photo_id}").json()
    assert ready["status"] == "checked"
    assert ready["width"] == 900
    assert client.get(f"/api/photos/{photo_id}/image", follow_redirects=False).status_code == 302


def test_processing_finishes_if_original_upload_already_replaced() -> None:
    """Если воркер успел записать чистый файл и упал, повтор не считает загрузку потерянной."""
    from app.api.deps import get_photo_processor
    from app.application.photos.service import (
        normalize_upload,
        process_accepted_upload,
        store_normalized,
    )
    from app.application.photos.uploads import upload_key
    from app.domain.photos.keys import photo_key
    from app.infrastructure.config import get_settings

    class Deferred:
        def submit(self, upload_id, repo, storage, settings):  # type: ignore[no-untyped-def]
            del upload_id, repo, storage, settings

    repo, storage = FakePhotoRepo(), MemoryStorage()
    app = make_app(repo, storage)
    app.dependency_overrides[get_photo_processor] = lambda: Deferred()
    pending = upload(TestClient(app), img_bytes())
    assert pending.status_code == 202
    photo_id = uuid.UUID(pending.json()["id"])
    normalized = normalize_upload(storage, photo_id)
    store_normalized(storage, photo_id, normalized)
    storage.delete(upload_key(photo_id))
    assert photo_key(photo_id) in storage.objects
    finished = process_accepted_upload(repo, storage, photo_id, settings=get_settings())
    assert finished is not None
    assert finished.status == "checked"
    assert upload_key(photo_id) not in storage.objects
    assert photo_key(photo_id) in storage.objects


@pytest.mark.face_check
def test_immediate_upload_rejects_photo_without_face(env, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Стенд обрабатывает загрузку в API: отказ лица должен быть и здесь."""
    monkeypatch.setattr(
        "app.application.photos.service.face_refusal",
        lambda jpeg: "no_face",
    )
    c, repo, _storage = env
    r = upload(c, img_bytes())
    assert r.status_code == 422
    assert r.json()["detail"] == "no_face"
    photo = next(iter(repo.items.values()))
    assert photo.status == "failed"
    assert photo.reject_code == "no_face"


@pytest.mark.face_check
def test_upload_check_does_not_ask_gender(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Пол на загрузке не спрашиваем: нейронка пола держала клиента десятки секунд."""
    from app.application.photos.service import face_refusal
    from app.infrastructure.razbor.engine_adapter import RazborEngine

    monkeypatch.setattr(
        "app.infrastructure.razbor.engine_adapter.upload_face_refusal", lambda data: None
    )

    def boom(self, data):  # type: ignore[no-untyped-def]
        raise AssertionError("gender model must not run on upload")

    monkeypatch.setattr(RazborEngine, "male_refusal", boom)
    assert face_refusal(b"jpeg") is None


def test_upload_alerts_owner_when_photo_is_accepted(env, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    sent: list[tuple[str, str | None]] = []
    monkeypatch.setattr(
        "app.api.photos.routes.safe_alert",
        lambda text, *, dedupe=None: sent.append((text, dedupe)),
    )
    c, _repo, _storage = env
    r = upload(c, img_bytes())
    assert r.status_code == 201
    assert len(sent) == 1
    assert sent[0][0] == "📷 Загрузил фото\nРезультат: фото принято"
    assert sent[0][1] is not None
    assert sent[0][1].startswith("photo_upload:")


def test_upload_alerts_owner_when_photo_is_rejected(env, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    sent: list[str] = []
    monkeypatch.setattr(
        "app.api.photos.routes.safe_alert",
        lambda text, *, dedupe=None: sent.append(text),
    )
    monkeypatch.setattr("app.application.photos.service.face_refusal", lambda jpeg: "no_face")
    c, _repo, _storage = env
    r = upload(c, img_bytes())
    assert r.status_code == 422
    assert sent == ["📷 Загрузил фото\nРезультат: отказ: лицо не найдено"]


def test_fallback_upload_through_api_goes_the_usual_way(env) -> None:  # type: ignore[no-untyped-def]
    """Обрыв сети до хранилища: тот же файл идёт через API и дальше обычным путём."""
    c, _repo, storage = env
    form = c.post("/api/photos/uploads").json()
    r = c.post(
        f"/api/photos/uploads/{form['upload_id']}/file",
        files={"file": ("me.jpg", img_bytes(), "image/jpeg")},
        data={"reason": "s3_network"},
    )
    assert r.status_code == 201, r.text
    assert storage.exists(form["fields"]["key"])
    done = c.post("/api/photos", json={"upload_id": form["upload_id"]})
    assert done.status_code == 201
    assert done.json()["status"] == "checked"


def test_fallback_upload_keeps_file_that_reached_storage(env) -> None:  # type: ignore[no-untyped-def]
    c, _, storage = env
    form = c.post("/api/photos/uploads").json()
    storage.put(form["fields"]["key"], b"direct", "image/jpeg")
    r = c.post(
        f"/api/photos/uploads/{form['upload_id']}/file",
        files={"file": ("me.jpg", b"fallback", "image/jpeg")},
    )
    assert r.status_code == 201
    assert storage.get(form["fields"]["key"]) == b"direct"


def test_fallback_upload_same_limits(env) -> None:  # type: ignore[no-untyped-def]
    c, _, storage = env
    form = c.post("/api/photos/uploads").json()
    url = f"/api/photos/uploads/{form['upload_id']}/file"
    empty = c.post(url, files={"file": ("me.jpg", b"", "image/jpeg")})
    assert empty.status_code == 422
    assert empty.json()["detail"] == "photo_empty"
    from app.domain.photos.validation import MAX_UPLOAD_BYTES

    big = c.post(url, files={"file": ("me.jpg", b"x" * (MAX_UPLOAD_BYTES + 1), "image/jpeg")})
    assert big.status_code == 413
    assert big.json()["detail"] == "photo_too_big"
    assert not storage.exists(form["fields"]["key"])
    stranger = TestClient(c.app)
    r = stranger.post(url, files={"file": ("me.jpg", img_bytes(), "image/jpeg")})
    assert r.status_code == 404


def test_chunked_upload_assembles_and_cleans_up_parts(env) -> None:  # type: ignore[no-untyped-def]
    """Загрузка по частям собирает исходный файл, чистит части и проходит обычную проверку."""
    c, _repo, storage = env
    raw = img_bytes()
    mid = len(raw) // 2
    parts = [raw[:mid], raw[mid:]]
    form = c.post("/api/photos/uploads").json()
    uid = form["upload_id"]

    r0 = c.post(
        f"/api/photos/uploads/{uid}/chunks/0",
        files={"file": ("me.jpg", parts[0], "application/octet-stream")},
        data={"total_chunks": "2"},
    )
    assert r0.status_code == 201, r0.text

    st = c.get(f"/api/photos/uploads/{uid}/chunks", params={"total_chunks": 2})
    assert st.status_code == 200
    assert st.json() == {"upload_id": uid, "received": [0], "complete": False}

    # Неполная сборка отклоняется
    incomplete = c.post(
        f"/api/photos/uploads/{uid}/chunks/complete",
        json={"total_chunks": 2, "content_type": "image/jpeg", "reason": "s3_timeout"},
    )
    assert incomplete.status_code == 422
    assert incomplete.json()["detail"] == "photo_chunks_incomplete"

    r1 = c.post(
        f"/api/photos/uploads/{uid}/chunks/1",
        files={"file": ("me.jpg", parts[1], "application/octet-stream")},
        data={"total_chunks": "2"},
    )
    assert r1.status_code == 201

    st2 = c.get(f"/api/photos/uploads/{uid}/chunks", params={"total_chunks": 2})
    assert st2.json()["complete"] is True
    assert st2.json()["received"] == [0, 1]

    comp = c.post(
        f"/api/photos/uploads/{uid}/chunks/complete",
        json={"total_chunks": 2, "content_type": "image/jpeg", "reason": "s3_timeout"},
    )
    assert comp.status_code == 201
    assert storage.get(form["fields"]["key"]) == raw
    assert not storage.exists(f"uploads/{uid}.part.0000")
    assert not storage.exists(f"uploads/{uid}.part.0001")

    # Повторный вызов complete идемпотентен
    comp2 = c.post(
        f"/api/photos/uploads/{uid}/chunks/complete",
        json={"total_chunks": 2, "content_type": "image/jpeg", "reason": "s3_timeout"},
    )
    assert comp2.status_code == 201

    done = c.post("/api/photos", json={"upload_id": uid})
    assert done.status_code == 201
    assert done.json()["status"] == "checked"


def test_chunked_upload_requires_draft_and_validates_bounds(env) -> None:  # type: ignore[no-untyped-def]
    c, _repo, _storage = env
    form = c.post("/api/photos/uploads").json()
    uid = form["upload_id"]

    stranger = TestClient(c.app)
    assert (
        stranger.post(
            f"/api/photos/uploads/{uid}/chunks/0",
            files={"file": ("me.jpg", b"abc", "application/octet-stream")},
            data={"total_chunks": "1"},
        ).status_code
        == 404
    )
    assert (
        stranger.get(
            f"/api/photos/uploads/{uid}/chunks", params={"total_chunks": 1}
        ).status_code
        == 404
    )
    assert (
        stranger.post(
            f"/api/photos/uploads/{uid}/chunks/complete",
            json={"total_chunks": 1},
        ).status_code
        == 404
    )

    bad_idx = c.post(
        f"/api/photos/uploads/{uid}/chunks/2",
        files={"file": ("me.jpg", b"abc", "application/octet-stream")},
        data={"total_chunks": "2"},
    )
    assert bad_idx.status_code == 422
    assert bad_idx.json()["detail"] == "photo_chunk_invalid"
