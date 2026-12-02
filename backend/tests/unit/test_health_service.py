import pytest
from app.core.config import Settings
from app.core.health import get_health_status
from pydantic import ValidationError


def test_get_health_status_returns_expected_fields() -> None:
    settings = Settings(
        app_name="LokVirsa Test API",
        app_version="0.1.0",
        app_env="test",
    )

    result = get_health_status(settings)

    assert result.status == "ok"
    assert result.service == "LokVirsa Test API"
    assert result.version == "0.1.0"
    assert result.environment == "test"


def test_cors_origin_list_parses_comma_separated_origins() -> None:
    settings = Settings(cors_origins="http://localhost:3000, https://lokvirsa.example")

    assert settings.cors_origin_list == [
        "http://localhost:3000",
        "https://lokvirsa.example",
    ]


def test_get_health_status_omits_metadata_in_production() -> None:
    settings = Settings(app_env="production")

    result = get_health_status(settings)

    assert result.status == "ok"
    assert result.version is None
    assert result.environment is None


def test_settings_normalizes_app_env_and_rejects_invalid_values() -> None:
    settings = Settings(app_env="  Production ")
    assert settings.app_env == "production"
    assert settings.is_development is False

    with pytest.raises(ValidationError):
        Settings(app_env="prod")


def test_settings_rejects_wildcard_cors_and_invalid_prefix() -> None:
    with pytest.raises(ValidationError):
        Settings(cors_origins="*")

    with pytest.raises(ValidationError):
        Settings(cors_origins="ftp://invalid.example")

    with pytest.raises(ValidationError):
        Settings(api_v1_prefix="api/v1/")
