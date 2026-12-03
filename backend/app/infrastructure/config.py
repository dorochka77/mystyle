"""Environment parsing and cached validated runtime configuration."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.application.config import AppConfig


class Settings(AppConfig, BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VG_", env_file=".env", extra="ignore", env_ignore_empty=True
    )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.assert_safe_for_production()
    return settings
