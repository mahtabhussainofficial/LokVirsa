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


def test_lessons_migration_offline_sql_upgrade_and_downgrade(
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

        upgrade_buf = io.StringIO()
        with redirect_stdout(upgrade_buf):
            command.upgrade(cfg, "20261202_0002:20261204_0003", sql=True)
        upgrade_sql = upgrade_buf.getvalue()

        assert "CREATE TYPE public.lesson_step_type" in upgrade_sql
        assert "CREATE TYPE public.difficulty_level" not in upgrade_sql
        assert "CREATE TYPE public.punjabi_script" not in upgrade_sql

        for table in ("lessons", "lesson_scripts", "lesson_steps"):
            assert f"CREATE TABLE public.{table}" in upgrade_sql
            assert f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;" in upgrade_sql
            assert f"REVOKE ALL ON TABLE public.{table} FROM PUBLIC;" in upgrade_sql
            assert f"GRANT SELECT ON TABLE public.{table} TO anon, authenticated;" in upgrade_sql
            assert f"GRANT INSERT ON TABLE public.{table}" not in upgrade_sql
            assert f"GRANT UPDATE ON TABLE public.{table}" not in upgrade_sql
            assert f"GRANT DELETE ON TABLE public.{table}" not in upgrade_sql
            assert f"CREATE POLICY {table}_select_published" in upgrade_sql

        assert "CREATE TRIGGER trg_lessons_set_updated_at" in upgrade_sql
        assert "CREATE TRIGGER trg_lesson_scripts_set_updated_at" in upgrade_sql
        assert "CREATE TRIGGER trg_lesson_steps_set_updated_at" in upgrade_sql
        assert "EXECUTE FUNCTION public.set_updated_at();" in upgrade_sql

        # Verify lesson_steps RLS requires both published lesson AND published target.
        assert "FROM public.alphabet_letters AS l" in upgrade_sql
        assert "FROM public.vocabulary_words AS w" in upgrade_sql
        assert "FROM public.example_sentences AS s" in upgrade_sql

        downgrade_buf = io.StringIO()
        with redirect_stdout(downgrade_buf):
            command.downgrade(cfg, "20261204_0003:20261202_0002", sql=True)
        downgrade_sql = downgrade_buf.getvalue()

        for table in ("lessons", "lesson_scripts", "lesson_steps"):
            assert (
                f"DROP POLICY IF EXISTS {table}_select_published ON public.{table};"
                in downgrade_sql
            )
            assert f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;" in downgrade_sql
            assert f"DROP TABLE public.{table}" in downgrade_sql

        assert "DROP TYPE public.lesson_step_type" in downgrade_sql
        assert "DROP TYPE public.difficulty_level" not in downgrade_sql
        assert "DROP TYPE public.punjabi_script" not in downgrade_sql
    finally:
        get_settings.cache_clear()


@pytest.mark.anyio
@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run live PostgreSQL lesson RLS tests.",
)
async def test_live_postgres_lessons_rls_and_step_target_visibility() -> None:
    test_db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(test_db_url, connect_args={"statement_cache_size": 0})
    cat_id = uuid.uuid4()
    letter_pub_id = uuid.uuid4()
    letter_draft_id = uuid.uuid4()
    word_pub_id = uuid.uuid4()
    word_draft_id = uuid.uuid4()
    sentence_pub_id = uuid.uuid4()
    sentence_draft_id = uuid.uuid4()
    lesson_pub_id = uuid.uuid4()
    lesson_draft_id = uuid.uuid4()
    step_letter_pub_id = uuid.uuid4()
    step_word_pub_id = uuid.uuid4()
    step_sentence_pub_id = uuid.uuid4()
    step_letter_draft_id = uuid.uuid4()
    step_word_draft_id = uuid.uuid4()
    step_sentence_draft_id = uuid.uuid4()
    step_on_draft_lesson_id = uuid.uuid4()

    try:
        async with engine.connect() as conn:
            tx = await conn.begin()
            try:
                await conn.execute(
                    text(
                        "INSERT INTO public.learning_categories (id, slug, is_published) "
                        "VALUES (:cid, :slug, true)"
                    ),
                    {"cid": cat_id, "slug": f"lesson-cat-{cat_id.hex[:8]}"},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.alphabet_letters (id, category_id, is_published) "
                        "VALUES (:lp, :cid, true), (:ld, :cid, false)"
                    ),
                    {"lp": letter_pub_id, "ld": letter_draft_id, "cid": cat_id},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.vocabulary_words "
                        "(id, category_id, english_meaning, is_published) VALUES "
                        "(:wp, :cid, 'water', true), (:wd, :cid, 'fire', false)"
                    ),
                    {"wp": word_pub_id, "wd": word_draft_id, "cid": cat_id},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.example_sentences "
                        "(id, word_id, english_translation, is_published) VALUES "
                        "(:sp, :wp, 'Drink water.', true), (:sd, :wp, 'Warm fire.', false)"
                    ),
                    {"sp": sentence_pub_id, "sd": sentence_draft_id, "wp": word_pub_id},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.lessons (id, category_id, slug, is_published) "
                        "VALUES (:lp, :cid, :sp, true), (:ld, :cid, :sd, false)"
                    ),
                    {
                        "lp": lesson_pub_id,
                        "ld": lesson_draft_id,
                        "cid": cat_id,
                        "sp": f"lpub-{lesson_pub_id.hex[:8]}",
                        "sd": f"ldraft-{lesson_draft_id.hex[:8]}",
                    },
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.lesson_scripts "
                        "(lesson_id, script, title, review_status, is_published, "
                        "reviewed_by, reviewed_at) VALUES "
                        "(:lp, 'roman', 'Published Lesson', 'approved', true, "
                        "'test-reviewer', CURRENT_TIMESTAMP), "
                        "(:ld, 'roman', 'Draft Lesson', 'draft', false, NULL, NULL)"
                    ),
                    {"lp": lesson_pub_id, "ld": lesson_draft_id},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.lesson_steps "
                        "(id, lesson_id, step_order, step_type, "
                        "letter_id, word_id, sentence_id) VALUES "
                        "(:slp, :lp, 1, 'letter_intro', :let_p, NULL, NULL), "
                        "(:swp, :lp, 2, 'word_card', NULL, :w_p, NULL), "
                        "(:ssp, :lp, 3, 'sentence_practice', NULL, NULL, :s_p), "
                        "(:sld, :lp, 4, 'letter_intro', :let_d, NULL, NULL), "
                        "(:swd, :lp, 5, 'word_card', NULL, :w_d, NULL), "
                        "(:ssd, :lp, 6, 'sentence_practice', NULL, NULL, :s_d), "
                        "(:sdl, :ld, 1, 'letter_intro', :let_p, NULL, NULL)"
                    ),
                    {
                        "slp": step_letter_pub_id,
                        "swp": step_word_pub_id,
                        "ssp": step_sentence_pub_id,
                        "sld": step_letter_draft_id,
                        "swd": step_word_draft_id,
                        "ssd": step_sentence_draft_id,
                        "sdl": step_on_draft_lesson_id,
                        "lp": lesson_pub_id,
                        "ld": lesson_draft_id,
                        "let_p": letter_pub_id,
                        "let_d": letter_draft_id,
                        "w_p": word_pub_id,
                        "w_d": word_draft_id,
                        "s_p": sentence_pub_id,
                        "s_d": sentence_draft_id,
                    },
                )

                for role in ("anon", "authenticated"):
                    await conn.execute(text(f"SET LOCAL ROLE {role}"))

                    visible_lessons = (
                        await conn.execute(
                            text(
                                "SELECT id FROM public.lessons WHERE id IN (:lp, :ld)"
                            ),
                            {"lp": lesson_pub_id, "ld": lesson_draft_id},
                        )
                    ).fetchall()
                    assert [r[0] for r in visible_lessons] == [lesson_pub_id]

                    visible_scripts = (
                        await conn.execute(
                            text(
                                "SELECT lesson_id FROM public.lesson_scripts "
                                "WHERE lesson_id IN (:lp, :ld)"
                            ),
                            {"lp": lesson_pub_id, "ld": lesson_draft_id},
                        )
                    ).fetchall()
                    assert [r[0] for r in visible_scripts] == [lesson_pub_id]

                    visible_steps = (
                        await conn.execute(
                            text(
                                "SELECT id FROM public.lesson_steps "
                                "WHERE lesson_id IN (:lp, :ld) ORDER BY step_order"
                            ),
                            {"lp": lesson_pub_id, "ld": lesson_draft_id},
                        )
                    ).fetchall()
                    assert [r[0] for r in visible_steps] == [
                        step_letter_pub_id,
                        step_word_pub_id,
                        step_sentence_pub_id,
                    ]

                    for stmt, params in (
                        (
                            "INSERT INTO public.lessons (category_id, slug) "
                            "VALUES (:cid, 'blocked')",
                            {"cid": cat_id},
                        ),
                        (
                            "INSERT INTO public.lesson_scripts (lesson_id, script, title) "
                            "VALUES (:lp, 'gurmukhi', 'Blocked')",
                            {"lp": lesson_pub_id},
                        ),
                        (
                            "INSERT INTO public.lesson_steps "
                            "(lesson_id, step_order, step_type, letter_id) "
                            "VALUES (:lp, 99, 'letter_intro', :let_p)",
                            {"lp": lesson_pub_id, "let_p": letter_pub_id},
                        ),
                    ):
                        with pytest.raises(SQLAlchemyError) as exc_info:
                            async with conn.begin_nested():
                                await conn.execute(text(stmt), params)
                        orig = getattr(exc_info.value, "orig", None)
                        assert getattr(orig, "sqlstate", None) == "42501"
            finally:
                await tx.rollback()
    finally:
        await engine.dispose()
