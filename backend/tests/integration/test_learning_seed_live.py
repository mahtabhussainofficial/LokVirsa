import os

import pytest
from app.modules.learning.models import VocabularyWord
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

                # Verify is_published=false across all four parent tables.
                cat_ids = [deterministic_seed_uuid(c.logical_key) for c in dataset.categories]
                letter_ids = [deterministic_seed_uuid(a.logical_key) for a in dataset.alphabets]
                word_ids = [deterministic_seed_uuid(w.logical_key) for w in dataset.vocabulary]
                sentence_ids = [
                    deterministic_seed_uuid(s.logical_key)
                    for w in dataset.vocabulary
                    for s in w.sentences
                ]

                for table, ids in (
                    ("learning_categories", cat_ids),
                    ("alphabet_letters", letter_ids),
                    ("vocabulary_words", word_ids),
                    ("example_sentences", sentence_ids),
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

                # Second run must be idempotent and preserve manual edit.
                async with session_factory() as session, session.begin():
                    second_res = await seed_learning_dataset(session, dataset)
                assert second_res.categories_inserted == 0
                assert second_res.alphabets_inserted == 0
                assert second_res.words_inserted == 0
                assert second_res.sentences_inserted == 0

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
        if table is VocabularyWord:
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

                for table, ids in (
                    ("learning_categories", cat_ids),
                    ("alphabet_letters", letter_ids),
                    ("vocabulary_words", word_ids),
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
