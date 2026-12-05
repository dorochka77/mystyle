from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.api import deps
from app.api.limits import rate_limit
from app.infrastructure.auth.sessions import MemorySessionStore, get_session_store
from app.infrastructure.ratelimit import MemoryLimiter, get_limiter
from main import create_app


def make(limiter: MemoryLimiter) -> TestClient:
    app = FastAPI()

    @app.get("/x", dependencies=[Depends(rate_limit("x", (2, 60)))])
    def x() -> dict[str, bool]:
        return {"ok": True}

    app.dependency_overrides[deps.get_limiter] = lambda: limiter
    return TestClient(app)


def test_blocks_after_limit() -> None:
    client = make(MemoryLimiter())
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 200
    r = client.get("/x")
    assert r.status_code == 429
    assert r.json()["detail"] == "too_many_requests"
    assert int(r.headers["Retry-After"]) > 0


def test_key_contains_ip() -> None:
    limiter = MemoryLimiter()
    client = make(limiter)
    for _ in range(3):
        client.get("/x")
    # Ключ счётчика содержит IP клиента, поэтому у разных адресов свои лимиты.
    assert any(k.startswith("x:60:testclient") for k in limiter.counts)


def test_login_request_is_limited() -> None:
    limiter = MemoryLimiter()
    app = create_app()
    app.dependency_overrides[get_limiter] = lambda: limiter
    app.dependency_overrides[get_session_store] = MemorySessionStore
    client = TestClient(app)
    codes = []
    for _ in range(6):
        # Без галочек сервер отвечает 422, но лимит считается раньше.
        codes.append(client.post("/api/auth/request", json={"email": "a@b.ru"}).status_code)
    assert codes[:5] == [422] * 5
    assert codes[5] == 429


def test_count_does_not_increment() -> None:
    limiter = MemoryLimiter()
    assert limiter.count("free_razbor:86400", 86400) == 0
    assert limiter.hit("free_razbor:86400", 86400) == 1
    assert limiter.count("free_razbor:86400", 86400) == 1
    assert limiter.count("free_razbor:86400", 86400) == 1
