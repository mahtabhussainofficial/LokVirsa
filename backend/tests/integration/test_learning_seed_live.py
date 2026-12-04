import os

import pytest
from app.modules.learning.lesson_models import LessonStep
from app.modules.learning.seed.cli import DEFAULT_DATA_DIR
from app.modules.learning.seed.loader import (
    deterministic_seed_uuid,
    pg_insert,
    seed_learning_dataset,
)
from app.modules.learning.seed.validator import load_and_validate_seed_dataset
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run live PostgreSQL seed idempotency tests.",
)


@pytest.mark.anyio
async def test_live_seed_idempotency_preserves_edits_and_keeps_draft_only() -> None:
    test_db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(test_db_url, connect_args={"statement_cache_size": 0})
    dataset = load_and_validate_seed_dataset(DEFAULT_DATA_DIR)

    try:
        async with engine.connect() as conn:
            outer_tx = await conn.begin()
            try:
                session_factory = async_sessionmaker(
                    bind=conn,
                    class_=AsyncSession,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )

                # First run inserts all records as drafts.
                async with session_factory() as session, session.begin():
                    first_res = await seed_learning_dataset(session, dataset)
                assert first_res.categories_inserted == 8
                assert first_res.words_inserted == len(dataset.vocabulary)
                assert first_res.lessons_inserted == len(dataset.lessons)

                # Verify is_published=false across all five parent tables.
                cat_ids = [deterministic_seed_uuid(c.logical_key) for c in dataset.categories]
                letter_ids = [deterministic_seed_uuid(a.logical_key) for a in dataset.alphabets]
                word_ids = [deterministic_seed_uuid(w.logical_key) for w in dataset.vocabulary]
                sentence_ids = [
                    deterministic_seed_uuid(s.logical_key)
                    for w in dataset.vocabulary
                    for s in w.sentences
                ]
                lesson_ids = [
                    deterministic_seed_uuid(lesson.logical_key) for lesson in dataset.lessons
                ]

                for table, ids in (
                    ("learning_categories", cat_ids),
                    ("alphabet_letters", letter_ids),
                    ("vocabulary_words", word_ids),
                    ("example_sentences", sentence_ids),
                    ("lessons", lesson_ids),
                ):
                    pub_count = (
                        await conn.execute(
                            text(
                                f"SELECT count(*) FROM public.{table} "
                                "WHERE id = ANY(:ids) AND is_published = true"
                            ),
                            {"ids": ids},
                        )
                    ).scalar_one()
                    assert pub_count == 0, f"Unexpected published rows in {table}"

                # Verify lesson_scripts default to review_status='draft' and is_published=false.
                unapproved_or_pub = (
                    await conn.execute(
                        text(
                            "SELECT count(*) FROM public.lesson_scripts "
                            "WHERE lesson_id = ANY(:ids) "
                            "AND (review_status != 'draft' OR is_published = true)"
                        ),
                        {"ids": lesson_ids},
                    )
                ).scalar_one()
                assert unapproved_or_pub == 0

                # Simulate manual edit + approval/publication on a lesson script.
                lesson_id = deterministic_seed_uuid(dataset.lessons[0].logical_key)
                first_script = next(iter(dataset.lessons[0].scripts.keys())).value
                await conn.execute(
                    text(
                        "UPDATE public.lesson_scripts "
                        "SET title = 'Manually Edited Lesson', review_notes = 'Editorial note' "
                        "WHERE lesson_id = :lid AND script = :scr"
                    ),
                    {"lid": lesson_id, "scr": first_script},
                )
                await conn.execute(
                    text(
                        "UPDATE public.lesson_scripts "
                        "SET review_status = 'approved', is_published = true, "
                        "reviewed_by = 'test-reviewer', reviewed_at = CURRENT_TIMESTAMP "
                        "WHERE lesson_id = :lid AND script = :scr"
                    ),
                    {"lid": lesson_id, "scr": first_script},
                )

                # Simulate manual edit on one category script title.
                cat_id = deterministic_seed_uuid(dataset.categories[0].logical_key)
                await conn.execute(
                    text(
                        "UPDATE public.learning_category_scripts "
                        "SET title = 'Manually Edited Title' "
                        "WHERE category_id = :cid AND script = 'roman'"
                    ),
                    {"cid": cat_id},
                )

                # Second run must be idempotent and preserve manual edits & editorial state.
                async with session_factory() as session, session.begin():
                    second_res = await seed_learning_dataset(session, dataset)
                assert second_res.categories_inserted == 0
                assert second_res.alphabets_inserted == 0
                assert second_res.words_inserted == 0
                assert second_res.sentences_inserted == 0
                assert second_res.lessons_inserted == 0
                assert second_res.lesson_scripts_inserted == 0
                assert second_res.lesson_steps_inserted == 0

                preserved_lesson = (
                    await conn.execute(
                        text(
                            "SELECT title, review_status, is_published, review_notes "
                            "FROM public.lesson_scripts "
                            "WHERE lesson_id = :lid AND script = :scr"
                        ),
                        {"lid": lesson_id, "scr": first_script},
                    )
                ).one()
                assert preserved_lesson == (
                    "Manually Edited Lesson",
                    "approved",
                    True,
                    "Editorial note",
                )

                preserved_title = (
                    await conn.execute(
                        text(
                            "SELECT title FROM public.learning_category_scripts "
                            "WHERE category_id = :cid AND script = 'roman'"
                        ),
                        {"cid": cat_id},
                    )
                ).scalar_one()
                assert preserved_title == "Manually Edited Title"
            finally:
                await outer_tx.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_live_seed_rolls_back_all_records_on_mid_execution_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(test_db_url, connect_args={"statement_cache_size": 0})
    dataset = load_and_validate_seed_dataset(DEFAULT_DATA_DIR)

    def failing_pg_insert(table: object) -> object:
        if table is LessonStep:
            raise RuntimeError("Simulated mid-seed failure")
        return pg_insert(table)

    monkeypatch.setattr("app.modules.learning.seed.loader.pg_insert", failing_pg_insert)

    try:
        async with engine.connect() as conn:
            outer_tx = await conn.begin()
            try:
                session_factory = async_sessionmaker(
                    bind=conn,
                    class_=AsyncSession,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )

                with pytest.raises(RuntimeError, match="Simulated mid-seed failure"):
                    async with session_factory() as session, session.begin():
                        await seed_learning_dataset(session, dataset)

                cat_ids = [deterministic_seed_uuid(c.logical_key) for c in dataset.categories]
                letter_ids = [deterministic_seed_uuid(a.logical_key) for a in dataset.alphabets]
                word_ids = [deterministic_seed_uuid(w.logical_key) for w in dataset.vocabulary]
                lesson_ids = [
                    deterministic_seed_uuid(lesson.logical_key) for lesson in dataset.lessons
                ]

                for table, ids in (
                    ("learning_categories", cat_ids),
                    ("alphabet_letters", letter_ids),
                    ("vocabulary_words", word_ids),
                    ("lessons", lesson_ids),
                ):
                    count = (
                        await conn.execute(
                            text(f"SELECT count(*) FROM public.{table} WHERE id = ANY(:ids)"),
                            {"ids": ids},
                        )
                    ).scalar_one()
                    assert count == 0, f"Partial seed rows remained in {table} after rollback"
            finally:
                await outer_tx.rollback()
    finally:
        await engine.dispose()
