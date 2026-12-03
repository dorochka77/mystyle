from fastapi.testclient import TestClient

from app.api.health import get_checks
from main import create_app


def make_client(db_ok: bool, redis_ok: bool) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_checks] = lambda: {
        "database": lambda: db_ok,
        "redis": lambda: redis_ok,
    }
    return TestClient(app)


def test_health_is_always_ok() -> None:
    response = make_client(False, False).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_when_all_dependencies_up() -> None:
    response = make_client(True, True).get("/api/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"] == {"database": True, "redis": True}


def test_ready_degraded_when_redis_down() -> None:
    response = make_client(True, False).get("/api/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
