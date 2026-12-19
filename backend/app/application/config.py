"""Validated configuration values, independent of environment loading."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, PostgresDsn, RedisDsn, SecretStr

from app.domain.payments.notifications import ROBOKASSA_NETWORKS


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

    # Платёжка — Robokassa. Тестовый режим: IsTest=1 и тестовые Пароль#1/#2 из кабинета.
    robokassa_merchant_login: str | None = None
    robokassa_password1: SecretStr | None = None
    robokassa_password2: SecretStr | None = None
    # Password3 нужен только для API возвратов; без него возвраты из админки недоступны.
    robokassa_password3: SecretStr | None = None
    robokassa_hash: Literal["md5", "sha1", "sha256", "sha512"] = "md5"
    robokassa_test_mode: bool = True
    # Ставка в чеке 54-ФЗ для ИП без НДС — none.
    robokassa_receipt_tax: Literal["none", "vat0", "vat5", "vat7", "vat10", "vat20", "vat22"] = (
        "none"
    )
    # Откуда принимаем ResultURL. По умолчанию — адреса из документации Robokassa.
    robokassa_webhook_networks: tuple[str, ...] = ROBOKASSA_NETWORKS

    # Почта для кодов входа. Локально и до подключения настоящего SMTP письма ловит Mailpit.
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_security: Literal["none", "starttls", "ssl"] = "none"
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str = "MyFace Style <noreply@myfacestyle.ru>"
    # Яндекс Cloud Postbox HTTPS API (AWS SES v2, порт 443). Работает, даже если хостер режет SMTP.
    postbox_endpoint_url: str = "https://postbox.cloud.yandex.net"
    postbox_region: str = "ru-central1"
    postbox_access_key_id: str | None = None
    postbox_secret_access_key: SecretStr | None = None

    # Уведомления владельцу в Telegram: новые оплаты и сбои. Без токена молчат.
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None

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
    # Бесплатный мини-разбор до оплаты (форма лица, цветотип, палитра + 1 образ с водяным знаком).
    free_preview_enabled: bool = True
    # Дневной потолок трат на бесплатные мини-разборы (МСК-день, в рублях). 0 отключает новые пробы.
    free_preview_daily_budget_rub: int = Field(default=200, ge=0)
    # Оценочная стоимость одной пробы (копейки, ~2.70 ₽) для резервирования дневного бюджета.
    free_preview_cost_kopecks: int = Field(default=270, ge=0)
    # Порог косинусного сходства SFace для отсечения дубликатов лица.
    free_preview_face_similarity: float = Field(default=0.6, ge=0.0, le=1.0)
    # Лимит бесплатных проб с одного IP за московские сутки.
    free_preview_ip_per_day: int = Field(default=3, ge=1)
    # Точка отсчёта денег в админке: выручка, налог, комиссия, расходы и «чистыми»
    # считаются только с этого момента. Оплаты в базе не трогаются (решение 12.12.2026).
    profit_since: datetime | None = None
    # Почты аккаунтов, которым разбор достаётся бесплатно, через запятую.
    # Почта подтверждена кодом из письма при входе. Пусто — бесплатных нет.
    free_emails: str = ""

    def is_free_email(self, email: str | None) -> bool:
        if not email:
            return False
        allowed = {e.strip().lower() for e in self.free_emails.split(",") if e.strip()}
        return email.strip().lower() in allowed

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

    def assert_safe_for_production(self) -> None:
        if self.environment is Environment.PRODUCTION:
            if self.free_razbor:
                raise RuntimeError("VG_FREE_RAZBOR is not allowed in production")
            if self.secret_key.get_secret_value() in {"", "dev-only-change-me"}:
                raise RuntimeError("VG_SECRET_KEY must be set in production")
            if len(self.secret_key.get_secret_value()) < 32:
                raise RuntimeError("VG_SECRET_KEY must be at least 32 characters")
            if not self.robokassa_merchant_login:
                raise RuntimeError("Production requires Robokassa shop credentials")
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
        if self.robokassa_merchant_login:
            p1 = self.robokassa_password1.get_secret_value() if self.robokassa_password1 else ""
            p2 = self.robokassa_password2.get_secret_value() if self.robokassa_password2 else ""
            if not p1 or not p2:
                raise RuntimeError("Robokassa passwords #1 and #2 must be configured")
        key = self.routerai_api_key.get_secret_value() if self.routerai_api_key else ""
        if self.generation_provider == "routerai" and not key:
            raise RuntimeError("VG_ROUTERAI_API_KEY must be set for the routerai provider")
