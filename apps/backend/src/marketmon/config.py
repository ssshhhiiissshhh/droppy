"""Конфигурация приложения через переменные окружения."""

from typing import Literal

from pydantic import Field, SecretStr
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
    # Прокси для бот-сессии (api.telegram.org). Нужен при разработке из РФ без VPN —
    # RKN блокирует api.telegram.org. Форматы: http://user:pass@host:port,
    # socks5://host:port. Пусто = без прокси.
    bot_proxy: str | None = None

    # БД
    database_url: str = Field(
        # 127.0.0.1 вместо localhost — на Windows localhost может резолвиться в IPv6,
        # 5433 чтобы не конфликтовать с системным Postgres если он стоит
        default="postgresql+asyncpg://droppy:droppy@127.0.0.1:5433/droppy",
        description="SQLAlchemy async DSN",
    )

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173"

    # Mini app — HTTPS URL фронта. В проде отдаётся Caddy на VPS, локально может быть ngrok.
    # Если не задан — бот не показывает кнопку открытия мини-аппа.
    miniapp_url: str | None = None

    # Public landing URL. Used in bot links to privacy policy and terms.
    landing_url: str = "https://droppy-chi.vercel.app"

    # WB worker
    price_poll_hour_utc: int = 3
    wb_batch_size: int = 100
    wb_hydration_batch_size: int = 5
    wb_hydration_interval_minutes: int = 30
    wb_hydration_max_history_attempts: int = 3
    wb_request_delay_seconds: float = 2.5
    wb_transient_retries: int = 2
    run_scheduler_in_backend: bool = True
    worker_heartbeat_seconds: int = 3600

    # Ozon. Storefront probing is best-effort; ImPrice remains the paid fallback.
    imprice_cabinet_id: str | None = None
    imprice_api_key: SecretStr | None = None
    ozon_storefront_enabled: bool = True
    ozon_storefront_timeout_seconds: float = 15.0
    ozon_storefront_impersonate: str = "chrome"
    ozon_poll_enabled: bool = False
    ozon_batch_size: int = 20
    ozon_request_delay_seconds: float = 0.5
    ozon_transient_retries: int = 2
    imprice_result_poll_attempts: int = 10
    imprice_result_poll_delay_seconds: float = 1.0

    # Бизнес-логика
    free_tier_slots: int = 20

    # Abuse protection. These are per process in the current single-backend deployment.
    api_add_subscription_rate_limit: int = 6
    api_add_subscription_rate_window_seconds: int = 60
    api_product_history_rate_limit: int = 120
    api_product_history_rate_window_seconds: int = 60
    bot_add_product_rate_limit: int = 5
    bot_add_product_rate_window_seconds: int = 60
    bot_fallback_reply_rate_limit: int = 10
    bot_fallback_reply_rate_window_seconds: int = 60
    bot_rate_notice_window_seconds: int = 60

    # Observability
    sentry_dsn: str | None = None
    env: Literal["dev", "prod"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


# Глобальный singleton, импортируется откуда угодно
settings = Settings()  # type: ignore[call-arg]
