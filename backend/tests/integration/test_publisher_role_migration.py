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
        assert "TO anon" not in upgrade_sql
        assert "TO authenticated" not in upgrade_sql

        for table in _PARENT_TABLES:
            assert f"GRANT SELECT ON TABLE public.{table} TO lokvirsa_publisher;" in upgrade_sql
            assert (
                f"GRANT UPDATE (is_published, updated_at) ON TABLE public.{table} "
                "TO lokvirsa_publisher;" in upgrade_sql
            )
            assert f"GRANT SELECT, UPDATE ON TABLE public.{table}" not in upgrade_sql
            assert f"CREATE POLICY {table}_publisher_select" in upgrade_sql
            assert f"CREATE POLICY {table}_publisher_update" in upgrade_sql

        for table in _SCRIPT_TABLES:
            assert f"GRANT SELECT ON TABLE public.{table} TO lokvirsa_publisher;" in upgrade_sql
            assert (
                "GRANT UPDATE (review_status, is_published, review_notes, reviewed_by, "
                f"reviewed_at, updated_at) ON TABLE public.{table} TO lokvirsa_publisher;"
                in upgrade_sql
            )
            assert f"GRANT SELECT, UPDATE ON TABLE public.{table}" not in upgrade_sql
            assert f"CREATE POLICY {table}_publisher_select" in upgrade_sql
            assert f"CREATE POLICY {table}_publisher_update" in upgrade_sql

        assert "GRANT SELECT ON TABLE public.lesson_steps TO lokvirsa_publisher;" in upgrade_sql
        assert "CREATE POLICY lesson_steps_publisher_select" in upgrade_sql
        assert (
            "GRANT SELECT, INSERT ON TABLE public.editorial_audit_logs TO lokvirsa_publisher;"
            in upgrade_sql
        )
        assert "CREATE POLICY editorial_audit_logs_publisher_select" in upgrade_sql
        assert "CREATE POLICY editorial_audit_logs_publisher_insert" in upgrade_sql

        downgrade_buf = io.StringIO()
        with redirect_stdout(downgrade_buf):
            command.downgrade(cfg, "20261205_0006:20261205_0005", sql=True)
        downgrade_sql = downgrade_buf.getvalue()

        assert (
            "DROP POLICY IF EXISTS editorial_audit_logs_publisher_insert "
            "ON public.editorial_audit_logs;" in downgrade_sql
        )
        assert (
            "REVOKE SELECT, INSERT ON TABLE public.editorial_audit_logs FROM lokvirsa_publisher;"
            in downgrade_sql
        )
        assert (
            "DROP POLICY IF EXISTS lesson_steps_publisher_select ON public.lesson_steps;"
            in downgrade_sql
        )
        for table in (*_PARENT_TABLES, *_SCRIPT_TABLES):
            assert f"DROP POLICY IF EXISTS {table}_publisher_update ON public.{table};" in (
                downgrade_sql
            )
            assert f"DROP POLICY IF EXISTS {table}_publisher_select ON public.{table};" in (
                downgrade_sql
            )
            assert f"REVOKE SELECT ON TABLE public.{table} FROM lokvirsa_publisher;" in (
                downgrade_sql
            )
        assert "REVOKE USAGE ON SCHEMA public FROM lokvirsa_publisher;" in downgrade_sql
        # Downgrade must never drop a potentially pre-existing role.
        assert "DROP ROLE" not in downgrade_sql
    finally:
        get_settings.cache_clear()
