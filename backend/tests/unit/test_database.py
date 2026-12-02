from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.core.config import Settings
from app.db.base import NAMING_CONVENTION, Base
from app.db.session import (
    DatabaseConfigurationError,
    check_database_connectivity,
    create_async_engine_from_settings,
    create_session_factory,
    get_db_session,
)
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession


def test_settings_validates_database_url_and_masks_secret() -> None:
    settings = Settings(database_url="postgresql+asyncpg://user:supersecret@localhost:5432/app")

    assert settings.database_url is not None
    assert "supersecret" not in repr(settings)
    assert "supersecret" not in str(settings.database_url)

    with pytest.raises(ValidationError):
        Settings(database_url="postgresql://user:pass@localhost:5432/app")

    with pytest.raises(ValidationError):
        Settings(db_pool_size=0)


def test_declarative_base_has_naming_convention_and_auth_stub() -> None:
    assert Base.metadata.naming_convention == NAMING_CONVENTION
    assert "auth.users" in Base.metadata.tables


def test_create_async_engine_requires_database_url() -> None:
    settings = Settings(database_url=None)

    with pytest.raises(DatabaseConfigurationError):
        create_async_engine_from_settings(settings)


@pytest.mark.anyio
async def test_create_async_engine_and_session_factory() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://postgres:password@localhost:5432/lokvirsa",
        db_pool_size=3,
        db_max_overflow=2,
        db_statement_cache_size=0,
    )
    engine = create_async_engine_from_settings(settings)
    try:
        assert isinstance(engine, AsyncEngine)
        assert engine.dialect.driver == "asyncpg"
        factory = create_session_factory(engine)
        assert factory.kw["expire_on_commit"] is False
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_check_database_connectivity_returns_true_on_success() -> None:
    connection = AsyncMock()
    connect_cm = AsyncMock()
    connect_cm.__aenter__.return_value = connection
    connect_cm.__aexit__.return_value = False

    engine = MagicMock(spec=AsyncEngine)
    engine.connect.return_value = connect_cm

    assert await check_database_connectivity(engine) is True
    connection.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_check_database_connectivity_returns_false_on_error() -> None:
    connection = AsyncMock()
    connection.execute.side_effect = SQLAlchemyError("connection refused")
    connect_cm = AsyncMock()
    connect_cm.__aenter__.return_value = connection
    connect_cm.__aexit__.return_value = False

    engine = MagicMock(spec=AsyncEngine)
    engine.connect.return_value = connect_cm

    assert await check_database_connectivity(engine) is False


@pytest.mark.anyio
async def test_get_db_session_raises_when_uninitialized() -> None:
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(db=None)))

    generator = get_db_session(request)  # type: ignore[arg-type]
    with pytest.raises(DatabaseConfigurationError):
        await generator.__anext__()


@pytest.mark.anyio
async def test_get_db_session_rolls_back_on_exception() -> None:
    session = AsyncMock(spec=AsyncSession)
    session_cm = AsyncMock()
    session_cm.__aenter__.return_value = session
    session_cm.__aexit__.return_value = False

    db_manager = SimpleNamespace(session_factory=MagicMock(return_value=session_cm))
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(db=db_manager)))

    generator = get_db_session(request)  # type: ignore[arg-type]
    yielded = await generator.__anext__()
    assert yielded is session

    with pytest.raises(RuntimeError, match="boom"):
        await generator.athrow(RuntimeError("boom"))

    session.rollback.assert_awaited_once()
