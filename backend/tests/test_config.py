import json

import pytest
from pydantic import SecretStr

from app.application.config import Environment
from app.infrastructure.config import Settings


def production_settings() -> Settings:
    return Settings(
        environment=Environment.PRODUCTION,
        secret_key=SecretStr("x" * 48),
        yookassa_shop_id="test-shop",
        yookassa_secret_key=SecretStr("live_test-only"),
        yookassa_vat_code=1,
        yookassa_payment_mode="full_payment",
        yookassa_payment_subject="service",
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


def test_production_allows_yookassa_test_shop() -> None:
    # Пока магазин ЮKassa в тестовом режиме, прод с ним запускается.
    production_settings().model_copy(
        update={"yookassa_secret_key": SecretStr("test_only")}
    ).assert_safe_for_production()


def test_yookassa_mode_follows_secret_prefix() -> None:
    live = production_settings()
    assert live.yookassa_test_mode is False
    test_shop = live.model_copy(update={"yookassa_secret_key": SecretStr("test_only")})
    assert test_shop.yookassa_test_mode is True
    local = Settings(_env_file=None, yookassa_secret_key=SecretStr("unprefixed"))
    assert local.yookassa_test_mode is True
    prod_unprefixed = production_settings().model_copy(
        update={"yookassa_secret_key": SecretStr("unprefixed")}
    )
    assert prod_unprefixed.yookassa_test_mode is False


def test_yookassa_test_mode_env_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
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
    monkeypatch.setenv("VG_YOOKASSA_TEST_MODE", "true")
    settings = Settings(_env_file=None)
    assert settings.yookassa_test_mode is False


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("yookassa_shop_id", None, "YooKassa shop"),
        ("generation_provider", "mock", "RouterAI"),
        ("admin_password", SecretStr("changeme"), "VG_ADMIN_PASSWORD"),
        ("public_url", "http://example.com", "HTTPS"),
        ("yookassa_secret_key", None, "credentials"),
        ("yookassa_vat_code", None, "receipt settings"),
        ("yookassa_payment_mode", None, "receipt settings"),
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
        # Swagger и схема в проде — только после входа в админку.
        assert client.get("/api/docs").status_code == 401
        assert client.get("/api/openapi.json").status_code == 401
        assert client.get("/api/fake-pay/nonexistent").status_code == 404
        # Уведомление не от ЮKassa — 404, без обращения к платёжке.
        body = {"type": "notification", "event": "payment.succeeded", "object": {"id": "x"}}
        assert client.post("/api/payments/yookassa/webhook", json=body).status_code == 404
    finally:
        config.get_settings.cache_clear()


def test_compose_empty_optional_fields_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    for field in (
        "YOOKASSA_VAT_CODE",
        "YOOKASSA_TAX_SYSTEM_CODE",
        "YOOKASSA_PAYMENT_MODE",
        "YOOKASSA_PAYMENT_SUBJECT",
        "SMTP_USER",
        "SMTP_PASSWORD",
    ):
        monkeypatch.setenv("VG_" + field, "")
    settings = Settings(_env_file=None)
    assert settings.yookassa_vat_code is None
    assert settings.yookassa_tax_system_code is None
    assert settings.yookassa_payment_mode is None
    assert settings.yookassa_payment_subject is None
    assert settings.smtp_user is None
    assert settings.smtp_password is None


def test_production_accepts_npd_without_54fz_receipt_codes() -> None:
    npd = production_settings().model_copy(
        update={
            "yookassa_vat_code": None,
            "yookassa_tax_system_code": None,
            "yookassa_payment_mode": None,
            "yookassa_payment_subject": None,
        }
    )
    npd.assert_safe_for_production()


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


def test_production_starts_without_npd_or_smtp() -> None:
    settings = production_settings().model_copy(
        update={
            "npd_inn": None,
            "npd_password": None,
            "smtp_user": None,
            "smtp_password": None,
        }
    )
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
