"""Application configuration loaded safely from environment variables."""

import re
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "staging", "production", "test"]
LLMProviderName = Literal["mock", "gemini"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
JwtAlgorithm = Literal["HS256"]
CookieSameSite = Literal["lax", "strict", "none"]

_WEAK_SECRET_SUBSTRINGS: tuple[str, ...] = (
    "changeme",
    "change-me",
    "placeholder",
    "your-secret",
    "default-secret",
    "secret-key-here",
)

_SAFE_MODEL_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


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
    test_database_url: SecretStr | None = None
    expected_db_endpoint: str | None = None
    google_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_max_retries: int = Field(default=2, ge=0, le=5)
    gemini_timeout_seconds: float | None = Field(default=None, gt=0.0, le=120.0)
    secret_key: SecretStr | None = None

    # Authentication, cookies, and CORS (Phase 7)
    jwt_issuer: str = "marketpilot-api"
    jwt_audience: str = "marketpilot-web"
    jwt_algorithm: JwtAlgorithm = "HS256"
    access_token_expire_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=30)
    cookie_secure: bool = True
    cookie_samesite: CookieSameSite = "lax"
    cookie_domain: str | None = None
    cors_allowed_origins: tuple[str, ...] = (
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    )

    log_level: LogLevel = "INFO"

    # Database pool defaults (conservative for Neon free/dev branches)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_recycle_seconds: int = Field(default=300, ge=30, le=3600)
    checkpoint_pool_min_size: int = Field(default=1, ge=1, le=20)
    checkpoint_pool_max_size: int = Field(default=5, ge=1, le=50)

    # Guardrails & execution limits
    max_agent_steps_per_run: int = Field(default=25, ge=1, le=50)
    max_retries_per_agent: int = Field(default=2, ge=0, le=5)
    max_revision_rounds: int = Field(default=2, ge=0, le=5)
    llm_timeout_seconds: float = Field(default=30.0, gt=0.0, le=120.0)
    global_kill_switch: bool = False

    @field_validator(
        "database_url",
        "test_database_url",
        "google_api_key",
        "gemini_timeout_seconds",
        "secret_key",
        "expected_db_endpoint",
        "cookie_domain",
        mode="before",
    )
    @classmethod
    def _empty_string_to_none(cls, value: object) -> object:
        """Treat blank `.env` placeholders (e.g. `GOOGLE_API_KEY=`) as unset."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("gemini_model", mode="after")
    @classmethod
    def _validate_gemini_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or not _SAFE_MODEL_NAME_PATTERN.match(cleaned):
            raise ValueError(
                "GEMINI_MODEL must be a valid model identifier without spaces or query parameters."
            )
        return cleaned

    @field_validator("expected_db_endpoint", mode="after")
    @classmethod
    def _normalize_endpoint(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if any(ch.isspace() for ch in cleaned) or "/" in cleaned or ":" in cleaned:
            raise ValueError("EXPECTED_DB_ENDPOINT must be a bare endpoint identifier.")
        return cleaned

    @field_validator("cookie_samesite", mode="before")
    @classmethod
    def _normalize_samesite(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return ()
            if raw.startswith("["):
                return raw
            return tuple(item.strip().rstrip("/") for item in raw.split(",") if item.strip())
        if isinstance(value, (list, tuple)):
            return tuple(
                item.strip().rstrip("/") if isinstance(item, str) else item for item in value
            )
        return value

    @field_validator("cors_allowed_origins", mode="after")
    @classmethod
    def _validate_cors_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        for origin in origins:
            if origin == "*":
                raise ValueError(
                    "CORS_ALLOWED_ORIGINS cannot include '*' when credentials are enabled."
                )
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    "Each CORS origin must be an explicit http(s) origin without a path."
                )
        return origins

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

        if self.checkpoint_pool_max_size < self.checkpoint_pool_min_size:
            raise ValueError(
                "CHECKPOINT_POOL_MAX_SIZE must be >= CHECKPOINT_POOL_MIN_SIZE."
            )

        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be True when COOKIE_SAMESITE=none.")

        if self.app_env in {"staging", "production"}:
            if self.database_url is None:
                raise ValueError(
                    f"DATABASE_URL is required when APP_ENV={self.app_env}."
                )
            if self.secret_key is None or len(self.secret_key.get_secret_value()) < 32:
                raise ValueError(
                    f"SECRET_KEY must be at least 32 characters when APP_ENV={self.app_env}."
                )
            if not self.cookie_secure:
                raise ValueError(
                    f"COOKIE_SECURE must be True when APP_ENV={self.app_env}."
                )

        return self

    def require_jwt_secret(self) -> str:
        """Return a validated high-entropy SECRET_KEY for JWT signing/verification."""
        if self.secret_key is None:
            raise ValueError("SECRET_KEY is required for JWT operations.")
        value = self.secret_key.get_secret_value()
        if len(value.encode("utf-8")) < 32:
            raise ValueError("SECRET_KEY must be at least 32 bytes for JWT signing.")
        lowered = value.lower()
        if any(marker in lowered for marker in _WEAK_SECRET_SUBSTRINGS):
            raise ValueError("SECRET_KEY must not be a placeholder or default value.")
        if len(set(value)) < 8:
            raise ValueError("SECRET_KEY has insufficient character diversity/entropy.")
        return value

    @property
    def is_mock_llm(self) -> bool:
        """Return True when configured to use the offline mock LLM provider."""
        return self.llm_provider == "mock"

    @property
    def effective_gemini_timeout_seconds(self) -> float:
        """Return Gemini timeout override or fall back to global llm_timeout_seconds."""
        return (
            self.gemini_timeout_seconds
            if self.gemini_timeout_seconds is not None
            else self.llm_timeout_seconds
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance.

    In tests, clear the cache with ``get_settings.cache_clear()`` after
    changing environment variables, or instantiate ``Settings(_env_file=None)``.
    """
    return Settings()
