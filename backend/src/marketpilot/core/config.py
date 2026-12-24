"""Application configuration loaded safely from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "staging", "production", "test"]
LLMProviderName = Literal["mock", "gemini"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Validated runtime settings for MarketPilot AI.

    In Mock Mode (``LLM_PROVIDER=mock``), no API keys or database credentials
    are required so local development and automated tests work offline.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "MarketPilot AI"
    app_env: AppEnv = "development"
    demo_mode: bool = True
    llm_provider: LLMProviderName = "mock"

    database_url: SecretStr | None = None
    google_api_key: SecretStr | None = None
    secret_key: SecretStr | None = None

    log_level: LogLevel = "INFO"

    # Guardrails & execution limits
    max_agent_steps_per_run: int = Field(default=15, ge=1, le=50)
    max_retries_per_agent: int = Field(default=2, ge=0, le=5)
    max_revision_rounds: int = Field(default=2, ge=0, le=5)
    llm_timeout_seconds: float = Field(default=30.0, gt=0.0, le=120.0)
    global_kill_switch: bool = False

    @field_validator("database_url", "google_api_key", "secret_key", mode="before")
    @classmethod
    def _empty_string_to_none(cls, value: object) -> object:
        """Treat blank `.env` placeholders (e.g. `GOOGLE_API_KEY=`) as unset."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("app_env", "llm_provider", mode="before")
    @classmethod
    def _normalize_lower(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @model_validator(mode="after")
    def _validate_mode_requirements(self) -> "Settings":
        if self.llm_provider == "gemini" and self.google_api_key is None:
            raise ValueError("GOOGLE_API_KEY is required when LLM_PROVIDER=gemini.")

        if self.app_env == "production":
            if self.database_url is None:
                raise ValueError("DATABASE_URL is required when APP_ENV=production.")
            if (
                self.secret_key is None
                or len(self.secret_key.get_secret_value()) < 32
            ):
                raise ValueError(
                    "SECRET_KEY must be at least 32 characters when APP_ENV=production."
                )

        return self

    @property
    def is_mock_llm(self) -> bool:
        """Return True when configured to use the offline mock LLM provider."""
        return self.llm_provider == "mock"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance.

    In tests, clear the cache with ``get_settings.cache_clear()`` after
    changing environment variables, or instantiate ``Settings(_env_file=None)``.
    """
    return Settings()
