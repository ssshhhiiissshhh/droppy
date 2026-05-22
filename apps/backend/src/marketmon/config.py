"""Конфигурация приложения через переменные окружения."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Глобальные настройки. Читаются из переменных окружения и/или .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Telegram
    bot_token: str = Field(..., description="Bot token из @BotFather")

    # БД
    database_url: str = Field(
        default="postgresql+asyncpg://droppy:droppy@localhost:5432/droppy",
        description="SQLAlchemy async DSN",
    )

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173"

    # WB worker
    wb_poll_interval_minutes: int = 240
    wb_batch_size: int = 100
    wb_request_delay_seconds: float = 2.5

    # Бизнес-логика
    free_tier_slots: int = 20

    # Observability
    sentry_dsn: str | None = None
    env: Literal["dev", "prod"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


# Глобальный singleton, импортируется откуда угодно
settings = Settings()  # type: ignore[call-arg]
