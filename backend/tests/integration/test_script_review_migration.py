import io
import re
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import get_settings

_EXPECTED_TRIGGER_CONTENT_COLS: dict[str, tuple[str, ...]] = {
    "learning_category_scripts": ("script", "title", "description"),
    "alphabet_letter_scripts": (
        "script",
        "character",
        "letter_name",
        "letter_order",
        "pronunciation_note",
    ),
    "vocabulary_word_scripts": (
        "script",
        "word_text",
        "starting_letter_id",
        "pronunciation_note",
    ),
    "example_sentence_scripts": ("script", "sentence_text", "pronunciation_note"),
    "lesson_scripts": ("script", "title", "summary"),
}


def _get_alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return cfg


def test_script_review_migration_offline_sql_upgrade_and_downgrade(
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
        assert script.get_heads() == ["20261205_0005"]
        rev = script.get_revision("20261205_0004")
        assert rev is not None
        assert rev.down_revision == "20261204_0003"

        upgrade_buf = io.StringIO()
        with redirect_stdout(upgrade_buf):
            command.upgrade(cfg, "20261204_0003:20261205_0004", sql=True)
        upgrade_sql = upgrade_buf.getvalue()

        assert (
            "CREATE TYPE public.review_status AS ENUM ('draft', 'in_review', 'approved')"
            in upgrade_sql
        )

        for table, content_cols in _EXPECTED_TRIGGER_CONTENT_COLS.items():
            assert f"ALTER TABLE public.{table} ADD COLUMN review_status" in upgrade_sql
            assert f"ALTER TABLE public.{table} ADD COLUMN is_published" in upgrade_sql
            assert f"ALTER TABLE public.{table} ADD COLUMN review_notes" in upgrade_sql
            assert f"ck_{table}_published_requires_approved" in upgrade_sql
            assert "CHECK (is_published = false OR review_status = 'approved')" in upgrade_sql
            assert f"CREATE INDEX ix_{table}_script_published_approved" in upgrade_sql
            assert "WHERE is_published = true AND review_status = 'approved'" in upgrade_sql

            # Trigger function checks exact content columns only (never review/publish metadata).
            fn_match = re.search(
                rf"CREATE FUNCTION public\.invalidate_{table}_on_content_edit\(\)(.*?)\$\$;",
                upgrade_sql,
                re.DOTALL,
            )
            assert fn_match is not None
            fn_body = fn_match.group(1)
            for col in content_cols:
                assert f"NEW.{col} IS DISTINCT FROM OLD.{col}" in fn_body
            for non_content_col in ("review_status", "is_published", "review_notes"):
                assert f"NEW.{non_content_col} IS DISTINCT FROM" not in fn_body
            assert "NEW.review_status := 'draft';" in fn_body
            assert "NEW.is_published := false;" in fn_body
            assert f"CREATE TRIGGER trg_{table}_invalidate_on_content_edit" in upgrade_sql

            # RLS policy requires published parent + approved published script.
            policy_match = re.search(
                rf"CREATE POLICY {table}_select_published\s+ON public\.{table}.*?;",
                upgrade_sql,
                re.DOTALL,
            )
            assert policy_match is not None
            policy_sql = policy_match.group(0)
            assert f"{table}.is_published = true" in policy_sql
            assert f"{table}.review_status = 'approved'" in policy_sql
            assert "parent.is_published = true" in policy_sql

        downgrade_buf = io.StringIO()
        with redirect_stdout(downgrade_buf):
            command.downgrade(cfg, "20261205_0004:20261204_0003", sql=True)
        downgrade_sql = downgrade_buf.getvalue()

        for table in _EXPECTED_TRIGGER_CONTENT_COLS:
            assert f"DROP POLICY IF EXISTS {table}_select_published ON public.{table};" in (
                downgrade_sql
            )
            assert f"CREATE POLICY {table}_select_published" in downgrade_sql
            assert (
                f"DROP TRIGGER IF EXISTS trg_{table}_invalidate_on_content_edit ON public.{table};"
                in downgrade_sql
            )
            assert (
                f"DROP FUNCTION IF EXISTS public.invalidate_{table}_on_content_edit();"
                in downgrade_sql
            )
            assert f"DROP INDEX public.ix_{table}_script_published_approved;" in downgrade_sql
            assert f"DROP CONSTRAINT ck_{table}_published_requires_approved" in downgrade_sql
            assert "DROP COLUMN review_notes" in downgrade_sql
            assert "DROP COLUMN is_published" in downgrade_sql
            assert "DROP COLUMN review_status" in downgrade_sql

        assert "DROP TYPE public.review_status;" in downgrade_sql
    finally:
        get_settings.cache_clear()
