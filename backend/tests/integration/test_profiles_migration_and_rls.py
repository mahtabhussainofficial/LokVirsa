import io
import json
import os
import uuid
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import get_settings
from app.db.base import auth_users_table, include_object
from app.modules.profiles.models import Profile
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine


def _get_alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return cfg


def test_alembic_include_object_excludes_auth_schema() -> None:
    assert include_object(auth_users_table, "users", "table", False, None) is False
    assert include_object(Profile.__table__, "profiles", "table", False, None) is True


def test_profiles_migration_offline_sql_upgrade_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:placeholder@localhost:5432/lokvirsa",
    )
    get_settings.cache_clear()

    try:
        upgrade_cfg = _get_alembic_config()
        script = ScriptDirectory.from_config(upgrade_cfg)
        assert script.get_heads() == ["20261204_0003"]

        upgrade_buf = io.StringIO()
        with redirect_stdout(upgrade_buf):
            command.upgrade(upgrade_cfg, "20261202_0001", sql=True)
        upgrade_sql = upgrade_buf.getvalue()

        assert "CREATE TYPE public.punjabi_script" in upgrade_sql
        assert "CREATE TABLE public.profiles" in upgrade_sql
        assert "DEFAULT CURRENT_TIMESTAMP NOT NULL" in upgrade_sql
        assert "SET search_path = ''" in upgrade_sql
        assert "FOREIGN KEY(id) REFERENCES auth.users (id) ON DELETE CASCADE" in upgrade_sql
        assert "ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;" in upgrade_sql
        assert "REVOKE ALL ON TABLE public.profiles FROM PUBLIC;" in upgrade_sql
        assert "REVOKE ALL ON TABLE public.profiles FROM anon;" in upgrade_sql
        assert (
            "GRANT SELECT, INSERT, UPDATE ON TABLE public.profiles TO authenticated;"
            in upgrade_sql
        )
        assert "CREATE POLICY profiles_select_own" in upgrade_sql
        assert "CREATE POLICY profiles_insert_own" in upgrade_sql
        assert "CREATE POLICY profiles_update_own" in upgrade_sql
        assert "USING (auth.uid() = id)" in upgrade_sql

        downgrade_cfg = _get_alembic_config()
        downgrade_buf = io.StringIO()
        with redirect_stdout(downgrade_buf):
            command.downgrade(downgrade_cfg, "20261202_0001:base", sql=True)
        downgrade_sql = downgrade_buf.getvalue()

        assert "DROP POLICY IF EXISTS profiles_update_own ON public.profiles;" in downgrade_sql
        assert "DROP POLICY IF EXISTS profiles_insert_own ON public.profiles;" in downgrade_sql
        assert "DROP POLICY IF EXISTS profiles_select_own ON public.profiles;" in downgrade_sql
        assert "ALTER TABLE public.profiles DISABLE ROW LEVEL SECURITY;" in downgrade_sql
        assert "DROP TABLE public.profiles" in downgrade_sql
        assert "DROP TYPE public.punjabi_script" in downgrade_sql
    finally:
        get_settings.cache_clear()


def _assert_rls_denied(exc: SQLAlchemyError) -> None:
    orig = getattr(exc, "orig", None)
    assert getattr(orig, "sqlstate", None) == "42501"


@pytest.mark.anyio
@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to an isolated PostgreSQL/Supabase test DB for live RLS tests.",
)
async def test_live_postgres_rls_own_profile_and_cross_user_denial() -> None:
    test_db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(test_db_url, connect_args={"statement_cache_size": 0})
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())

    try:
        async with engine.connect() as conn:
            tx = await conn.begin()
            try:
                await conn.execute(
                    text("INSERT INTO auth.users (id) VALUES (:ua), (:ub)"),
                    {"ua": user_a, "ub": user_b},
                )

                # User A inserts, selects, and updates own profile under RLS.
                await conn.execute(text("SET LOCAL ROLE authenticated"))
                await conn.execute(
                    text("SELECT set_config('request.jwt.claims', :claims, true)"),
                    {"claims": json.dumps({"sub": user_a, "role": "authenticated"})},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.profiles (id, display_name, preferred_script) "
                        "VALUES (:id, 'Asha', 'shahmukhi')"
                    ),
                    {"id": user_a},
                )
                own_rows = (
                    await conn.execute(
                        text("SELECT display_name FROM public.profiles WHERE id = :id"),
                        {"id": user_a},
                    )
                ).fetchall()
                assert own_rows == [("Asha",)]

                own_update = await conn.execute(
                    text("UPDATE public.profiles SET display_name = 'Asha K' WHERE id = :id"),
                    {"id": user_a},
                )
                assert own_update.rowcount == 1

                # Cross-user INSERT by User A for User B must be denied by RLS.
                with pytest.raises(SQLAlchemyError) as insert_exc:
                    async with conn.begin_nested():
                        await conn.execute(
                            text(
                                "INSERT INTO public.profiles (id, display_name) "
                                "VALUES (:id, 'Spoofed')"
                            ),
                            {"id": user_b},
                        )
                _assert_rls_denied(insert_exc.value)

                # Own UPDATE attempting to reassign id to User B must be denied by WITH CHECK.
                with pytest.raises(SQLAlchemyError) as update_exc:
                    async with conn.begin_nested():
                        await conn.execute(
                            text("UPDATE public.profiles SET id = :new_id WHERE id = :old_id"),
                            {"new_id": user_b, "old_id": user_a},
                        )
                _assert_rls_denied(update_exc.value)

                # Switch to User B: cross-user SELECT returns empty and UPDATE affects 0 rows.
                await conn.execute(
                    text("SELECT set_config('request.jwt.claims', :claims, true)"),
                    {"claims": json.dumps({"sub": user_b, "role": "authenticated"})},
                )
                rows = (
                    await conn.execute(
                        text("SELECT id FROM public.profiles WHERE id = :id"),
                        {"id": user_a},
                    )
                ).fetchall()
                assert rows == []

                cross_update = await conn.execute(
                    text("UPDATE public.profiles SET display_name = 'Hacked' WHERE id = :id"),
                    {"id": user_a},
                )
                assert cross_update.rowcount == 0
            finally:
                await tx.rollback()
    finally:
        await engine.dispose()
