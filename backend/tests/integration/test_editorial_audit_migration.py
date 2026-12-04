import io
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import get_settings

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


def test_editorial_audit_migration_offline_sql_upgrade_and_downgrade(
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
        rev = script.get_revision("20261205_0005")
        assert rev is not None
        assert rev.down_revision == "20261205_0004"

        upgrade_buf = io.StringIO()
        with redirect_stdout(upgrade_buf):
            command.upgrade(cfg, "20261205_0004:20261205_0005", sql=True)
        upgrade_sql = upgrade_buf.getvalue()

        for table in _SCRIPT_TABLES:
            assert f"ALTER TABLE public.{table} ADD COLUMN reviewed_by" in upgrade_sql
            assert f"ALTER TABLE public.{table} ADD COLUMN reviewed_at" in upgrade_sql
            assert f"ck_{table}_approved_requires_reviewer" in upgrade_sql

        assert "CREATE TABLE public.editorial_audit_logs" in upgrade_sql
        assert "ALTER TABLE public.editorial_audit_logs ENABLE ROW LEVEL SECURITY;" in upgrade_sql
        assert "REVOKE ALL ON TABLE public.editorial_audit_logs FROM anon, authenticated;" in (
            upgrade_sql
        )

        downgrade_buf = io.StringIO()
        with redirect_stdout(downgrade_buf):
            command.downgrade(cfg, "20261205_0005:20261205_0004", sql=True)
        downgrade_sql = downgrade_buf.getvalue()

        assert "DROP TABLE public.editorial_audit_logs;" in downgrade_sql
        for table in _SCRIPT_TABLES:
            assert f"DROP CONSTRAINT ck_{table}_approved_requires_reviewer" in downgrade_sql
            assert "DROP COLUMN reviewed_at" in downgrade_sql
            assert "DROP COLUMN reviewed_by" in downgrade_sql
    finally:
        get_settings.cache_clear()
