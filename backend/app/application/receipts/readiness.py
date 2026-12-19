"""Whether NPD receipt formation and email delivery can run from current env."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import SecretStr

from app.application.config import AppConfig

NPD_INN_KEY = "NPD_INN"
NPD_PASSWORD_KEY = "NPD_PASSWORD"  # noqa: S105 — имя переменной окружения
SMTP_USER_KEY = "SMTP_USER"
SMTP_PASSWORD_KEY = "SMTP_PASSWORD"  # noqa: S105 — имя переменной окружения


def is_filled(value: str | SecretStr | None) -> bool:
    if value is None:
        return False
    raw = value.get_secret_value() if isinstance(value, SecretStr) else value
    return bool(str(raw).strip())


@dataclass(frozen=True)
class ReceiptsReadiness:
    formation_ready: bool
    delivery_ready: bool
    formation_missing: tuple[str, ...]
    delivery_missing: tuple[str, ...]

    @classmethod
    def ready(cls) -> ReceiptsReadiness:
        return cls(True, True, (), ())

    @classmethod
    def from_settings(cls, settings: AppConfig) -> ReceiptsReadiness:
        formation_missing: list[str] = []
        if not is_filled(settings.npd_inn):
            formation_missing.append(NPD_INN_KEY)
        if not is_filled(settings.npd_password):
            formation_missing.append(NPD_PASSWORD_KEY)
        delivery_missing: list[str] = []
        postbox_ready = is_filled(settings.postbox_access_key_id) and is_filled(
            settings.postbox_secret_access_key
        )
        if not postbox_ready:
            if not is_filled(settings.smtp_user):
                delivery_missing.append(SMTP_USER_KEY)
            if not is_filled(settings.smtp_password):
                delivery_missing.append(SMTP_PASSWORD_KEY)
        return cls(
            formation_ready=not formation_missing,
            delivery_ready=not delivery_missing,
            formation_missing=tuple(formation_missing),
            delivery_missing=tuple(delivery_missing),
        )
