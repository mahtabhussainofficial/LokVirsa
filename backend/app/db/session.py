import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings

logger = logging.getLogger(__name__)


class DatabaseConfigurationError(RuntimeError):
    """Raised when database operations are requested without valid configuration."""


def create_async_engine_from_settings(settings: Settings) -> AsyncEngine:
    """Create a configured SQLAlchemy 2.0 async engine for PostgreSQL + asyncpg."""
    if settings.database_url is None:
        raise DatabaseConfigurationError("DATABASE_URL is not configured.")

    return create_async_engine(
        settings.database_url.get_secret_value(),
        echo=settings.db_echo,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        connect_args={"statement_cache_size": settings.db_statement_cache_size},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given AsyncEngine."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


class DatabaseManager:
    """Manages the application's AsyncEngine and AsyncSession factory lifecycle."""

    def __init__(self, settings: Settings) -> None:
        self.engine: AsyncEngine = create_async_engine_from_settings(settings)
        self.session_factory: async_sessionmaker[AsyncSession] = create_session_factory(
            self.engine
        )

    async def dispose(self) -> None:
        """Dispose of the underlying engine connection pool."""
        await self.engine.dispose()


async def check_database_connectivity(
    engine: AsyncEngine,
    *,
    timeout_seconds: float = 3.0,
) -> bool:
    """Verify database connectivity by executing a lightweight SELECT 1 query."""

    async def _ping() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(_ping(), timeout=timeout_seconds)
        return True
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        logger.warning("Database connectivity check failed: %s", type(exc).__name__)
        return False


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a scoped AsyncSession with safe rollback/cleanup."""
    db_manager: DatabaseManager | None = getattr(request.app.state, "db", None)
    if db_manager is None:
        raise DatabaseConfigurationError("Database is not initialized.")

    async with db_manager.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def apply_rls_context(
    session: AsyncSession,
    *,
    user_id: str,
    role: str = "authenticated",
) -> None:
    """Bind Supabase RLS identity for the current transaction only.

    Important PostgreSQL security note:
    A connection authenticated as the table owner (e.g. `postgres`) or a
    `BYPASSRLS` role bypasses Row Level Security by default. Executing
    `SET LOCAL ROLE authenticated` alongside `set_config('request.jwt.claims', ..., true)`
    inside a transaction switches to the non-owner `authenticated` role and
    populates `auth.uid()` strictly from the server-verified JWT identity.
    """
    if not session.in_transaction():
        raise RuntimeError("apply_rls_context must be called inside an active transaction.")
    if role != "authenticated":
        raise ValueError("RLS role must be 'authenticated'.")

    canonical_user_id = str(UUID(user_id))
    claims_json = json.dumps({"sub": canonical_user_id, "role": role})
    await session.execute(text("SET LOCAL ROLE authenticated"))
    await session.execute(
        text("SELECT set_config('request.jwt.claims', :claims, true)"),
        {"claims": claims_json},
    )


async def apply_anon_rls_context(session: AsyncSession) -> None:
    """Bind PostgreSQL `anon` role for the current transaction only.

    Ensures public read-only endpoints enforce RLS (`is_published = true`)
    even when the application connects as the database owner.
    """
    if not session.in_transaction():
        raise RuntimeError("apply_anon_rls_context must be called inside an active transaction.")
    await session.execute(text("SET LOCAL ROLE anon"))


async def get_public_db_session(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AsyncIterator[AsyncSession]:
    """Yield a transaction-scoped AsyncSession running under the `anon` RLS role."""
    async with session.begin():
        await apply_anon_rls_context(session)
        yield session
