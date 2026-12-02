from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import get_settings
from app.db.session import DatabaseManager
from app.main import create_app
from fastapi.testclient import TestClient


def test_readiness_endpoint_returns_503_when_db_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    try:
        test_app = create_app()
        with TestClient(test_app) as client:
            response = client.get("/api/v1/health/ready")
    finally:
        get_settings.cache_clear()

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_lifespan_initializes_and_disposes_db_and_readiness_checks_connectivity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:password@localhost:5432/lokvirsa",
    )
    get_settings.cache_clear()
    try:
        test_app = create_app()
        with (
            patch(
                "app.api.v1.health.check_database_connectivity",
                new=AsyncMock(return_value=True),
            ),
            TestClient(test_app) as client,
        ):
            assert isinstance(test_app.state.db, DatabaseManager)
            response = client.get("/api/v1/health/ready")
    finally:
        get_settings.cache_clear()

    assert response.status_code == 200
    assert response.json()["data"] == {"status": "ok", "database": "ok"}


def test_readiness_endpoint_returns_503_when_db_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:password@localhost:5432/lokvirsa",
    )
    get_settings.cache_clear()
    try:
        test_app = create_app()
        with (
            patch(
                "app.api.v1.health.check_database_connectivity",
                new=AsyncMock(return_value=False),
            ),
            TestClient(test_app) as client,
        ):
            response = client.get("/api/v1/health/ready")
    finally:
        get_settings.cache_clear()

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_alembic_config_and_script_directory_load_cleanly() -> None:
    backend_dir = Path(__file__).resolve().parents[2]
    alembic_ini = backend_dir / "alembic.ini"
    assert alembic_ini.is_file()

    config = Config(str(alembic_ini))
    config.set_main_option("script_location", str(backend_dir / "alembic"))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["20261202_0002"]
