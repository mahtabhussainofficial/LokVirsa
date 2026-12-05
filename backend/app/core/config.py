from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "test", "staging", "production"]


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables."""

    app_name: str = "LokVirsa API"
    app_version: str = "0.1.0"
    app_env: AppEnv = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"

    # Database (PostgreSQL + asyncpg)
    database_url: SecretStr | None = None
    publish_database_url: SecretStr | None = None
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout: int = Field(default=30, ge=1, le=300)
    db_pool_recycle: int = Field(default=1800, ge=60)
    db_statement_cache_size: int = Field(default=0, ge=0)
    db_echo: bool = False

    # Rate Limiting
    rate_limit_enabled: bool = True
    rate_limit_requests: int = Field(default=120, ge=1, le=10000)
    rate_limit_sensitive_requests: int = Field(default=30, ge=1, le=1000)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)

    # Supabase Auth & JWT Verification
    supabase_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_audience: str = "authenticated"
    supabase_jwks_cache_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    supabase_jwks_timeout_seconds: float = Field(default=5.0, gt=0.0, le=30.0)

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("app_env", mode="before")
    @classmethod
    def normalize_app_env(cls, value: object) -> object:
        """Normalize environment names to lowercase before Literal validation."""
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure the versioned API prefix starts with '/' and has no trailing '/'."""
        cleaned = value.strip()
        if not cleaned.startswith("/") or len(cleaned) < 2 or cleaned.endswith("/"):
            raise ValueError("api_v1_prefix must start with '/' and must not end with '/'.")
        return cleaned

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        """Reject wildcard origins and require explicit http/https origins."""
        origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        for origin in origins:
            if origin == "*":
                raise ValueError("Wildcard '*' is not allowed in cors_origins with credentials.")
            if not origin.startswith(("http://", "https://")):
                raise ValueError(f"Invalid CORS origin scheme: {origin}")
        return value

    @field_validator("database_url", "publish_database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        """Require postgresql+asyncpg scheme when a database URL is configured."""
        if value is None:
            return None
        raw_url = value.get_secret_value().strip()
        if not raw_url:
            return None
        if not raw_url.startswith("postgresql+asyncpg://"):
            raise ValueError("database_url must use the 'postgresql+asyncpg://' scheme.")
        return SecretStr(raw_url)

    @field_validator("supabase_url", "supabase_jwt_issuer", "supabase_jwks_url")
    @classmethod
    def validate_supabase_http_url(cls, value: str | None) -> str | None:
        """Normalize and validate optional Supabase HTTP(S) URLs."""
        if value is None:
            return None
        cleaned = value.strip().rstrip("/")
        if not cleaned:
            return None
        parsed = urlsplit(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
            raise ValueError(
                "Supabase URLs must be valid 'http://' or 'https://' URLs with a host."
            )
        return cleaned

    @model_validator(mode="after")
    def enforce_https_supabase_urls_outside_development(self) -> "Settings":
        """Require HTTPS for Supabase URL, issuer, and JWKS outside development."""
        if self.is_development:
            return self

        for field_name, url_value in (
            ("supabase_url", self.supabase_url),
            ("supabase_jwt_issuer", self.supabase_jwt_issuer),
            ("supabase_jwks_url", self.supabase_jwks_url),
        ):
            if url_value is not None and urlsplit(url_value).scheme != "https":
                raise ValueError(
                    f"{field_name} must use 'https://' in {self.app_env} environments."
                )
        return self

    @model_validator(mode="after")
    def enforce_production_safety_settings(self) -> "Settings":
        """Reject unsafe debug/transport settings in staging and production."""
        if self.app_env not in ("staging", "production"):
            return self

        if self.db_echo:
            raise ValueError(f"db_echo must be false in {self.app_env} environments.")

        for origin in self.cors_origin_list:
            parsed = urlsplit(origin)
            if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
                raise ValueError(
                    f"Non-localhost CORS origin '{origin}' must use 'https://' in {self.app_env}."
                )
        return self

    @field_validator("supabase_jwt_audience")
    @classmethod
    def validate_supabase_audience(cls, value: str) -> str:
        """Ensure JWT audience is non-empty."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("supabase_jwt_audience must not be empty.")
        return cleaned

    @property
    def is_development(self) -> bool:
        """Return True when running in local development mode."""
        return self.app_env == "development"

    @property
    def resolved_supabase_jwt_issuer(self) -> str | None:
        """Return explicit issuer or derive it from SUPABASE_URL."""
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer
        if self.supabase_url:
            return f"{self.supabase_url}/auth/v1"
        return None

    @property
    def resolved_supabase_jwks_url(self) -> str | None:
        """Return explicit JWKS URL or derive it from SUPABASE_URL."""
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.supabase_url:
            return f"{self.supabase_url}/auth/v1/.well-known/jwks.json"
        return None

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
