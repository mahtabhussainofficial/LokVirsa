from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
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
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout: int = Field(default=30, ge=1, le=300)
    db_pool_recycle: int = Field(default=1800, ge=60)
    db_statement_cache_size: int = Field(default=0, ge=0)
    db_echo: bool = False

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

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        """Require postgresql+asyncpg scheme when DATABASE_URL is configured."""
        if value is None:
            return None
        raw_url = value.get_secret_value().strip()
        if not raw_url:
            return None
        if not raw_url.startswith("postgresql+asyncpg://"):
            raise ValueError("database_url must use the 'postgresql+asyncpg://' scheme.")
        return SecretStr(raw_url)

    @property
    def is_development(self) -> bool:
        """Return True when running in local development mode."""
        return self.app_env == "development"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
