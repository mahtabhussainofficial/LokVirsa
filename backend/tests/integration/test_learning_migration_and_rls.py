import io
import os
import uuid
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import get_settings
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine


def _get_alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return cfg


def test_learning_migration_offline_sql_upgrade_and_downgrade(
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

        upgrade_buf = io.StringIO()
        with redirect_stdout(upgrade_buf):
            command.upgrade(cfg, "20261202_0001:20261202_0002", sql=True)
        upgrade_sql = upgrade_buf.getvalue()

        assert "CREATE TYPE public.difficulty_level" in upgrade_sql
        assert "CREATE TYPE public.punjabi_script" not in upgrade_sql

        expected_tables = (
            "learning_categories",
            "learning_category_scripts",
            "alphabet_letters",
            "alphabet_letter_scripts",
            "vocabulary_words",
            "vocabulary_word_scripts",
            "example_sentences",
            "example_sentence_scripts",
        )
        for table in expected_tables:
            assert f"CREATE TABLE public.{table}" in upgrade_sql
            assert f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;" in upgrade_sql
            assert f"REVOKE ALL ON TABLE public.{table} FROM PUBLIC;" in upgrade_sql
            assert f"GRANT SELECT ON TABLE public.{table} TO anon, authenticated;" in upgrade_sql
            assert f"GRANT INSERT ON TABLE public.{table}" not in upgrade_sql
            assert f"GRANT UPDATE ON TABLE public.{table}" not in upgrade_sql
            assert f"GRANT DELETE ON TABLE public.{table}" not in upgrade_sql
            assert f"CREATE POLICY {table}_select_published" in upgrade_sql

        assert "USING (is_published = true);" in upgrade_sql
        assert "AND parent.is_published = true" in upgrade_sql

        downgrade_buf = io.StringIO()
        with redirect_stdout(downgrade_buf):
            command.downgrade(cfg, "20261202_0002:20261202_0001", sql=True)
        downgrade_sql = downgrade_buf.getvalue()

        for table in expected_tables:
            assert f"DROP POLICY IF EXISTS {table}_select_published ON public.{table};" in (
                downgrade_sql
            )
            assert f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;" in downgrade_sql
            assert f"DROP TABLE public.{table}" in downgrade_sql

        assert "DROP TYPE public.difficulty_level" in downgrade_sql
        assert "DROP TYPE public.punjabi_script" not in downgrade_sql
    finally:
        get_settings.cache_clear()


@pytest.mark.anyio
@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to an isolated PostgreSQL/Supabase test DB for live RLS tests.",
)
async def test_live_postgres_learning_rls_published_visibility_and_read_only() -> None:
    test_db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(test_db_url, connect_args={"statement_cache_size": 0})
    pub_cat_id = str(uuid.uuid4())
    draft_cat_id = str(uuid.uuid4())

    try:
        async with engine.connect() as conn:
            tx = await conn.begin()
            try:
                await conn.execute(
                    text(
                        "INSERT INTO public.learning_categories (id, slug, is_published) "
                        "VALUES (:pub_id, :pub_slug, true), (:draft_id, :draft_slug, false)"
                    ),
                    {
                        "pub_id": pub_cat_id,
                        "pub_slug": f"pub-{pub_cat_id[:8]}",
                        "draft_id": draft_cat_id,
                        "draft_slug": f"draft-{draft_cat_id[:8]}",
                    },
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.learning_category_scripts "
                        "(category_id, script, title, review_status, is_published, "
                        "reviewed_by, reviewed_at) VALUES "
                        "(:pub_id, 'shahmukhi', 'Published', 'approved', true, "
                        "'test-reviewer', CURRENT_TIMESTAMP), "
                        "(:draft_id, 'shahmukhi', 'Draft', 'draft', false, NULL, NULL)"
                    ),
                    {"pub_id": pub_cat_id, "draft_id": draft_cat_id},
                )

                for role in ("anon", "authenticated"):
                    await conn.execute(text(f"SET LOCAL ROLE {role}"))
                    visible = (
                        await conn.execute(
                            text(
                                "SELECT category_id FROM public.learning_category_scripts "
                                "WHERE category_id IN (:pub_id, :draft_id)"
                            ),
                            {"pub_id": pub_cat_id, "draft_id": draft_cat_id},
                        )
                    ).fetchall()
                    assert [str(r[0]) for r in visible] == [pub_cat_id]

                    with pytest.raises(SQLAlchemyError) as exc_info:
                        async with conn.begin_nested():
                            await conn.execute(
                                text(
                                    "INSERT INTO public.learning_categories (slug) "
                                    "VALUES ('blocked')"
                                )
                            )
                    orig = getattr(exc_info.value, "orig", None)
                    assert getattr(orig, "sqlstate", None) == "42501"
            finally:
                await tx.rollback()
    finally:
        await engine.dispose()
