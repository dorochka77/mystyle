import os

import pytest

# Тесты не видят настоящих ключей окружения разработчика: локальный прогон = CI.
_KEEP = ("VG_ENVIRONMENT", "VG_DATABASE_URL", "VG_INTEGRATION_")
for _name in [n for n in os.environ if n.startswith("VG_") and not n.startswith(_KEEP)]:
    del os.environ[_name]
os.environ.setdefault("VG_ENVIRONMENT", "test")


@pytest.fixture(autouse=True)
def _skip_face_check_unless_asked(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    """Синтетические картинки в тестах без лица.
    Саму проверку лица включают тесты с маркером face_check."""
    if request.node.get_closest_marker("face_check"):
        return
    monkeypatch.setattr("app.application.photos.service.face_refusal", lambda jpeg: None)
