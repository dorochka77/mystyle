"""Validated configuration values, independent of environment loading."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, PostgresDsn, RedisDsn, SecretStr

from app.domain.payments.notifications import YOOKASSA_NETWORKS


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    PRODUCTION = "production"


class AppConfig(BaseModel):
    environment: Environment = Environment.LOCAL
    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+psycopg://videograph:videograph@localhost:5432/videograph")
    )
    redis_url: RedisDsn = Field(default=RedisDsn("redis://localhost:6379/0"))
    secret_key: SecretStr = Field(default=SecretStr("dev-only-change-me"))
    log_level: str = "INFO"

    # Приватное S3-хранилище для фото и роликов.
    s3_endpoint_url: str = "http://localhost:8333"
    s3_region: str = "us-east-1"
    s3_access_key: SecretStr = Field(default=SecretStr("local"))
    s3_secret_key: SecretStr = Field(default=SecretStr("local"))
    s3_bucket: str = "videograph"
    # Адрес S3, который видит браузер (подписанные ссылки). Локально это порт SeaweedFS на хосте,
    # на проде совпадает с s3_endpoint_url. Пусто — берём s3_endpoint_url.
    s3_public_endpoint_url: str | None = None
    # Сколько живёт подписанная ссылка на файл.
    s3_url_ttl_seconds: int = 600

    # Черновик фото живёт сутки, если заказ так и не оформлен.
    photo_draft_ttl_hours: int = 24

    # Платёжка — только ЮKassa. Режим магазина берётся из префикса секрета: test_ или live_.
    yookassa_shop_id: str | None = None
    yookassa_secret_key: SecretStr | None = None
    # Фискальные настройки вводит оператор по согласованию с бухгалтером.
    yookassa_vat_code: int | None = Field(default=None, ge=1)
    yookassa_tax_system_code: int | None = Field(default=None, ge=1, le=6)
    yookassa_payment_mode: Literal["full_payment"] | None = None
    yookassa_payment_subject: Literal["service", "intellectual_activity", "commodity"] | None = None
    # Откуда принимаем уведомления ЮKassa. По умолчанию — официальный список адресов.
    yookassa_webhook_networks: tuple[str, ...] = YOOKASSA_NETWORKS

    # Почта для кодов входа. Локально и до подключения настоящего SMTP письма ловит Mailpit.
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_security: Literal["none", "starttls", "ssl"] = "none"
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str = "MyFace Style <noreply@myfacevideo.ru>"

    # «Мой налог»: ИНН и пароль ЛК ФЛ (не пароль Госуслуг). Токены сессии хранятся в БД.
    npd_inn: str | None = None
    npd_password: SecretStr | None = None

    # Генерация видео. mock — ролик из кадра через FFmpeg, без денег; routerai — настоящая.
    generation_provider: Literal["mock", "routerai"] = "mock"
    routerai_api_key: SecretStr | None = None
    # Пробный стенд: разбор без входа и оплаты, за каждый запуск платим RouterAI.
    # В боевом режиме запрещено. Лимит запусков в сутки на весь стенд.
    free_razbor: bool = False
    free_razbor_per_day: int = Field(default=20, ge=1)
    # Пул соединений одного процесса к Postgres. Сумма по процессам API и воркеров
    # плюс запас должна быть меньше max_connections у базы (по умолчанию 400).
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=5, ge=0)
    db_pool_timeout: int = Field(default=30, ge=1)

    # Одновременных задач у провайдера: 0 — без ограничений (решение 25.11.2026).
    generation_max_parallel: int = Field(default=0, ge=0)
    # Срок ожидания в очереди; ошибка не инициирует возврат.
    generation_deadline_minutes: int = 50

    # Вход в админку по логину и паролю. Пустой пароль — админка закрыта для всех.
    admin_login: str = "admin"
    admin_password: SecretStr = Field(default=SecretStr("changeme"))
    admin_session_hours: int = 168

    # Адрес сайта для ссылок в письмах.
    public_url: str = "http://localhost:8090"

    # Сессия входа живёт 30 дней.
    session_ttl_days: int = 30

    @property
    def yookassa_test_mode(self) -> bool:
        key = self.yookassa_secret_key.get_secret_value() if self.yookassa_secret_key else ""
        if key.startswith("test_"):
            return True
        if key.startswith("live_"):
            return False
        return self.environment is not Environment.PRODUCTION

    def assert_safe_for_production(self) -> None:
        if self.environment is Environment.PRODUCTION:
            if self.free_razbor:
                raise RuntimeError("VG_FREE_RAZBOR is not allowed in production")
            if self.secret_key.get_secret_value() in {"", "dev-only-change-me"}:
                raise RuntimeError("VG_SECRET_KEY must be set in production")
            if len(self.secret_key.get_secret_value()) < 32:
                raise RuntimeError("VG_SECRET_KEY must be at least 32 characters")
            if not self.yookassa_shop_id:
                raise RuntimeError("Production requires YooKassa shop credentials")
            if self.generation_provider != "routerai":
                raise RuntimeError("Production requires the RouterAI provider")
            if (
                self.admin_password.get_secret_value() in {"", "changeme"}
                or len(self.admin_password.get_secret_value()) < 16
            ):
                raise RuntimeError("Production requires a strong VG_ADMIN_PASSWORD")
            if not self.public_url.startswith("https://"):
                raise RuntimeError("Production requires an HTTPS VG_PUBLIC_URL")
            if not self.s3_endpoint_url or self.s3_endpoint_url.startswith("http://localhost"):
                raise RuntimeError("Production requires VG_S3_ENDPOINT_URL")
            if not self.s3_bucket.strip():
                raise RuntimeError("Production requires VG_S3_BUCKET")
            access = self.s3_access_key.get_secret_value()
            secret_key = self.s3_secret_key.get_secret_value()
            placeholder = "local"
            if not access or not secret_key or access == placeholder or secret_key == placeholder:
                raise RuntimeError("Production requires VG_S3_ACCESS_KEY and VG_S3_SECRET_KEY")
        if self.yookassa_shop_id:
            if not self.yookassa_secret_key or not self.yookassa_secret_key.get_secret_value():
                raise RuntimeError("YooKassa shop credentials must be configured")
            receipt_fields = (
                self.yookassa_vat_code,
                self.yookassa_payment_mode,
                self.yookassa_payment_subject,
                self.yookassa_tax_system_code,
            )
            if any(field is not None for field in receipt_fields) and (
                not self.yookassa_vat_code
                or not self.yookassa_payment_mode
                or not self.yookassa_payment_subject
            ):
                raise RuntimeError("YooKassa receipt settings must be explicitly configured")
        key = self.routerai_api_key.get_secret_value() if self.routerai_api_key else ""
        if self.generation_provider == "routerai" and not key:
            raise RuntimeError("VG_ROUTERAI_API_KEY must be set for the routerai provider")
