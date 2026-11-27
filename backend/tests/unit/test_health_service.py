from app.core.config import Settings
from app.core.health import get_health_status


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
