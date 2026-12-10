import json

import pytest
from pydantic import SecretStr

from app.application.config import Environment
from app.infrastructure.config import Settings


def production_settings() -> Settings:
    return Settings(
        environment=Environment.PRODUCTION,
        secret_key=SecretStr("x" * 48),
        robokassa_merchant_login="demo-shop",
        robokassa_password1=SecretStr("pass1"),
        robokassa_password2=SecretStr("pass2"),
        robokassa_test_mode=False,
        generation_provider="routerai",
        routerai_api_key=SecretStr("test-only"),
        admin_password=SecretStr("test-only-password"),
        public_url="https://videograph.example",
        s3_endpoint_url="https://s3.example.test",
        s3_public_endpoint_url="https://s3.example.test",
        s3_bucket="media-bucket",
        s3_access_key=SecretStr("s3-access"),
        s3_secret_key=SecretStr("s3-secret"),
    )


def test_production_rejects_default_secret() -> None:
    with pytest.raises(RuntimeError, match="VG_SECRET_KEY"):
        Settings(environment=Environment.PRODUCTION).assert_safe_for_production()


def test_production_rejects_short_secret() -> None:
    with pytest.raises(RuntimeError, match="32"):
        Settings(
            environment=Environment.PRODUCTION, secret_key=SecretStr("short")
        ).assert_safe_for_production()


def test_production_accepts_explicit_safe_settings() -> None:
    production_settings().assert_safe_for_production()


def test_production_allows_robokassa_test_mode() -> None:
    production_settings().model_copy(
        update={"robokassa_test_mode": True}
    ).assert_safe_for_production()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("robokassa_merchant_login", None, "Robokassa shop"),
        ("generation_provider", "mock", "RouterAI"),
        ("admin_password", SecretStr("changeme"), "VG_ADMIN_PASSWORD"),
        ("public_url", "http://example.com", "HTTPS"),
        ("robokassa_password1", None, "passwords"),
        ("robokassa_password2", SecretStr(""), "passwords"),
        ("routerai_api_key", None, "VG_ROUTERAI_API_KEY"),
    ],
)
def test_production_rejects_incomplete_configuration(
    field: str, value: object, message: str
) -> None:
    settings = production_settings().model_copy(update={field: value})
    with pytest.raises(RuntimeError, match=message):
        settings.assert_safe_for_production()


def test_docs_and_fake_payments_hidden_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from app.infrastructure import config
    from main import create_app

    for name, value in production_settings().model_dump().items():
        if value is None:
            continue
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if isinstance(value, bool):
            value = str(value).lower()
        if isinstance(value, tuple):
            value = json.dumps(list(value))
        monkeypatch.setenv("VG_" + name.upper(), str(value))
    config.get_settings.cache_clear()
    try:
        client = TestClient(create_app())
        assert client.get("/api/docs").status_code == 401
        assert client.get("/api/openapi.json").status_code == 401
        assert client.get("/api/fake-pay/nonexistent").status_code == 404
        assert (
            client.post(
                "/api/payments/robokassa/result",
                data={"OutSum": "1.00", "InvId": "1", "SignatureValue": "x"},
            ).status_code
            == 404
        )
    finally:
        config.get_settings.cache_clear()


def test_compose_empty_optional_fields_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    for field in (
        "ROBOKASSA_PASSWORD3",
        "SMTP_USER",
        "SMTP_PASSWORD",
    ):
        monkeypatch.setenv("VG_" + field, "")
    settings = Settings(_env_file=None)
    assert settings.robokassa_password3 is None
    assert settings.smtp_user is None
    assert settings.smtp_password is None


def test_production_starts_without_password3_or_smtp() -> None:
    settings = production_settings().model_copy(
        update={
            "robokassa_password3": None,
            "npd_inn": None,
            "npd_password": None,
            "smtp_user": None,
            "smtp_password": None,
        }
    )
    settings.assert_safe_for_production()


def test_production_requires_explicit_s3_settings() -> None:
    for field, value, message in (
        ("s3_endpoint_url", "http://localhost:8333", "VG_S3_ENDPOINT_URL"),
        ("s3_bucket", "", "VG_S3_BUCKET"),
        ("s3_access_key", SecretStr("local"), "VG_S3_ACCESS_KEY"),
        ("s3_secret_key", SecretStr(""), "VG_S3_SECRET_KEY"),
    ):
        settings = production_settings().model_copy(update={field: value})
        with pytest.raises(RuntimeError, match=message):
            settings.assert_safe_for_production()


def test_empty_npd_env_values_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    for field in ("NPD_INN", "NPD_PASSWORD", "SMTP_USER", "SMTP_PASSWORD"):
        monkeypatch.setenv("VG_" + field, "")
    settings = Settings(_env_file=None)
    assert settings.npd_inn is None
    assert settings.npd_password is None
    assert settings.smtp_user is None
    assert settings.smtp_password is None


def test_receipts_readiness_treats_blank_and_partial_as_not_ready() -> None:
    from app.application.receipts.readiness import ReceiptsReadiness

    blank = ReceiptsReadiness.from_settings(Settings(_env_file=None))
    assert blank.formation_ready is False
    assert blank.delivery_ready is False
    assert blank.formation_missing == ("NPD_INN", "NPD_PASSWORD")
    assert blank.delivery_missing == ("SMTP_USER", "SMTP_PASSWORD")

    partial = Settings(
        _env_file=None,
        npd_inn="  123456789012  ",
        npd_password=SecretStr(""),
        smtp_user="mail@example.com",
        smtp_password=None,
    )
    ready = ReceiptsReadiness.from_settings(partial)
    assert ready.formation_ready is False
    assert ready.formation_missing == ("NPD_PASSWORD",)
    assert ready.delivery_ready is False
    assert ready.delivery_missing == ("SMTP_PASSWORD",)

    complete = Settings(
        _env_file=None,
        npd_inn="123456789012",
        npd_password=SecretStr("lkfl-password"),
        smtp_user="mail@example.com",
        smtp_password=SecretStr("smtp-secret"),
    )
    ok = ReceiptsReadiness.from_settings(complete)
    assert ok.formation_ready is True
    assert ok.delivery_ready is True
    assert ok.formation_missing == ()
    assert ok.delivery_missing == ()
