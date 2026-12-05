import io
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import get_settings

_PARENT_TABLES: tuple[str, ...] = (
    "learning_categories",
    "alphabet_letters",
    "vocabulary_words",
    "example_sentences",
    "lessons",
)

_SCRIPT_TABLES: tuple[str, ...] = (
    "learning_category_scripts",
    "alphabet_letter_scripts",
    "vocabulary_word_scripts",
    "example_sentence_scripts",
    "lesson_scripts",
)

_ALL_PROTECTED_TABLES: tuple[str, ...] = (
    *_PARENT_TABLES,
    *_SCRIPT_TABLES,
    "lesson_steps",
    "editorial_audit_logs",
)

_PUBLIC_FUNCTIONS: tuple[str, ...] = (
    "editorial_transition_script_review",
    "editorial_publish_script",
    "editorial_publish_parent",
    "editorial_unpublish_script",
    "editorial_unpublish_parent",
)


def _get_alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return cfg


def test_publisher_role_migration_offline_sql_upgrade_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:placeholder@localhost:5432/lokvirsa",
    )
    get_settings.cache_clear()

    try:
        cfg = _get_alembic_config()
        script = ScriptDirectory.from_config(cfg)
        assert script.get_heads() == ["20261205_0006"]
        rev = script.get_revision("20261205_0006")
        assert rev is not None
        assert rev.down_revision == "20261205_0005"

        upgrade_buf = io.StringIO()
        with redirect_stdout(upgrade_buf):
            command.upgrade(cfg, "20261205_0005:20261205_0006", sql=True)
        upgrade_sql = upgrade_buf.getvalue()

        assert "CREATE ROLE lokvirsa_publisher" in upgrade_sql
        assert "NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT" in upgrade_sql
        assert "existing_unsafe" in upgrade_sql
        assert "GRANT USAGE ON SCHEMA public TO lokvirsa_publisher;" in upgrade_sql
        assert "FOR ALL" not in upgrade_sql
        assert "FOR DELETE" not in upgrade_sql
        assert "GRANT UPDATE" not in upgrade_sql
        assert "GRANT INSERT" not in upgrade_sql
        assert "SECURITY DEFINER" in upgrade_sql
        assert "SET search_path = pg_catalog, public" in upgrade_sql
        assert "pg_catalog.coalesce" not in upgrade_sql.lower()
        assert "coalesce(" in upgrade_sql.lower()
        assert "select distinct" not in upgrade_sql.lower()
        assert "db_session_user" in upgrade_sql
        assert "trg_editorial_audit_logs_immutable" in upgrade_sql
        assert "prevent_editorial_audit_log_mutation" in upgrade_sql

        for table in _ALL_PROTECTED_TABLES:
            assert f"GRANT SELECT ON TABLE public.{table} TO lokvirsa_publisher;" in upgrade_sql
            assert f"CREATE POLICY {table}_publisher_select" in upgrade_sql
            assert f"CREATE POLICY {table}_publisher_update" not in upgrade_sql

        for fn in _PUBLIC_FUNCTIONS:
            assert f"CREATE FUNCTION public.{fn}" in upgrade_sql
            assert f"GRANT EXECUTE ON FUNCTION public.{fn}" in upgrade_sql
            assert f"REVOKE ALL ON FUNCTION public.{fn}" in upgrade_sql

        downgrade_buf = io.StringIO()
        with redirect_stdout(downgrade_buf):
            command.downgrade(cfg, "20261205_0006:20261205_0005", sql=True)
        downgrade_sql = downgrade_buf.getvalue()

        for fn in _PUBLIC_FUNCTIONS:
            assert f"REVOKE EXECUTE ON FUNCTION public.{fn}" in downgrade_sql
            assert f"DROP FUNCTION IF EXISTS public.{fn}" in downgrade_sql

        for table in _ALL_PROTECTED_TABLES:
            assert f"DROP POLICY IF EXISTS {table}_publisher_select ON public.{table};" in (
                downgrade_sql
            )
            assert f"REVOKE SELECT ON TABLE public.{table} FROM lokvirsa_publisher;" in (
                downgrade_sql
            )

        assert "DROP TRIGGER IF EXISTS trg_editorial_audit_logs_immutable" in downgrade_sql
        assert "DROP COLUMN db_session_user" in downgrade_sql
        assert "REVOKE USAGE ON SCHEMA public FROM lokvirsa_publisher;" in downgrade_sql
        # Downgrade must never drop a potentially pre-existing role.
        assert "DROP ROLE" not in downgrade_sql
    finally:
        get_settings.cache_clear()


def test_migrations_0004_and_0005_have_fail_closed_downgrade_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:placeholder@localhost:5432/lokvirsa",
    )
    get_settings.cache_clear()

    try:
        cfg = _get_alembic_config()

        dg_0005_buf = io.StringIO()
        with redirect_stdout(dg_0005_buf):
            command.downgrade(cfg, "20261205_0005:20261205_0004", sql=True)
        dg_0005 = dg_0005_buf.getvalue()
        assert "Refusing 20261205_0005 downgrade" in dg_0005
        assert dg_0005.index("Refusing 20261205_0005 downgrade") < dg_0005.index(
            "DROP TABLE public.editorial_audit_logs"
        )

        dg_0004_buf = io.StringIO()
        with redirect_stdout(dg_0004_buf):
            command.downgrade(cfg, "20261205_0004:20261204_0003", sql=True)
        dg_0004 = dg_0004_buf.getvalue()
        assert "Refusing 20261205_0004 downgrade" in dg_0004
        assert dg_0004.index("Refusing 20261205_0004 downgrade") < dg_0004.index(
            "DROP POLICY IF EXISTS"
        )
    finally:
        get_settings.cache_clear()
