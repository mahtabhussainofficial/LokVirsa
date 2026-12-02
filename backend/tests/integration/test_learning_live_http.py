import os
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from app.core.config import Settings
from app.db.session import DatabaseManager, apply_anon_rls_context, get_db_session
from app.main import create_app
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run live PostgreSQL HTTP integration tests.",
)


@pytest.mark.anyio
async def test_live_learning_http_endpoints_under_anon_rls() -> None:
    test_db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(test_db_url, connect_args={"statement_cache_size": 0})

    cat_pub = uuid.uuid4()
    cat_draft = uuid.uuid4()
    letter_alif = uuid.uuid4()
    letter_bey = uuid.uuid4()
    letter_draft = uuid.uuid4()
    word_pub = uuid.uuid4()
    word_draft = uuid.uuid4()
    sent_pub = uuid.uuid4()
    sent_draft = uuid.uuid4()
    slug_suffix = cat_pub.hex[:8]

    executed_sql: list[str] = []

    def _record_sql(
        _conn: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        executed_sql.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _record_sql)

    try:
        async with engine.connect() as conn:
            outer_tx = await conn.begin()
            try:
                await conn.execute(
                    text(
                        "INSERT INTO public.learning_categories "
                        "(id, slug, difficulty_level, sort_order, is_published) VALUES "
                        "(:cp, :sp, 'beginner', 1, true), "
                        "(:cd, :sd, 'beginner', 2, false)"
                    ),
                    {
                        "cp": cat_pub,
                        "sp": f"live-pub-{slug_suffix}",
                        "cd": cat_draft,
                        "sd": f"live-draft-{slug_suffix}",
                    },
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.learning_category_scripts "
                        "(category_id, script, title, description) VALUES "
                        "(:cp, 'shahmukhi', 'پنجابی', 'بنیادی'), "
                        "(:cp, 'gurmukhi', 'ਪੰਜਾਬੀ', 'ਮੁੱਢਲੇ'), "
                        "(:cd, 'shahmukhi', 'مسودہ', NULL)"
                    ),
                    {"cp": cat_pub, "cd": cat_draft},
                )

                await conn.execute(
                    text(
                        "INSERT INTO public.alphabet_letters "
                        "(id, category_id, ipa, difficulty_level, is_published) VALUES "
                        "(:la, :cp, '/ɑː/', 'beginner', true), "
                        "(:lb, :cp, '/b/', 'beginner', true), "
                        "(:ld, :cp, '/x/', 'advanced', false)"
                    ),
                    {"la": letter_alif, "lb": letter_bey, "ld": letter_draft, "cp": cat_pub},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.alphabet_letter_scripts "
                        "(letter_id, script, character, letter_name, letter_order) VALUES "
                        "(:la, 'shahmukhi', 'ا', 'Alif', 1), "
                        "(:lb, 'shahmukhi', 'ب', 'Bey', 2), "
                        "(:lb, 'gurmukhi', 'ਬ', 'Babba', 1), "
                        "(:la, 'gurmukhi', 'ਅ', 'Aira', 2), "
                        "(:ld, 'shahmukhi', 'خ', 'Khe', 3)"
                    ),
                    {"la": letter_alif, "lb": letter_bey, "ld": letter_draft},
                )

                await conn.execute(
                    text(
                        "INSERT INTO public.vocabulary_words "
                        "(id, category_id, difficulty_level, english_meaning, is_published) "
                        "VALUES "
                        "(:wp, :cp, 'beginner', 'Apple', true), "
                        "(:wd, :cp, 'beginner', 'Secret Draft', false)"
                    ),
                    {"wp": word_pub, "wd": word_draft, "cp": cat_pub},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.vocabulary_word_scripts "
                        "(word_id, script, word_text, starting_letter_id) VALUES "
                        "(:wp, 'shahmukhi', 'سیب', :lb), "
                        "(:wp, 'roman', 'Seb', NULL), "
                        "(:wd, 'shahmukhi', 'خفیہ', :ld)"
                    ),
                    {"wp": word_pub, "wd": word_draft, "lb": letter_bey, "ld": letter_draft},
                )

                await conn.execute(
                    text(
                        "INSERT INTO public.example_sentences "
                        "(id, word_id, difficulty_level, sort_order, english_translation, "
                        "is_published) VALUES "
                        "(:sp, :wp, 'beginner', 1, 'Sweet apple.', true), "
                        "(:sd, :wp, 'beginner', 2, 'Draft sentence.', false)"
                    ),
                    {"sp": sent_pub, "sd": sent_draft, "wp": word_pub},
                )
                await conn.execute(
                    text(
                        "INSERT INTO public.example_sentence_scripts "
                        "(sentence_id, script, sentence_text) VALUES "
                        "(:sp, 'shahmukhi', 'مٹھا سیب۔'), "
                        "(:sd, 'shahmukhi', 'خفیہ جملہ۔')"
                    ),
                    {"sp": sent_pub, "sd": sent_draft},
                )

                session_factory = async_sessionmaker(
                    bind=conn,
                    class_=AsyncSession,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )

                test_app = create_app()

                async def override_get_db_session() -> AsyncIterator[AsyncSession]:
                    async with session_factory() as session:
                        yield session

                # Override only get_db_session so get_public_db_session + repository run real SQL.
                test_app.dependency_overrides[get_db_session] = override_get_db_session

                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=test_app),
                    base_url="http://testserver",
                ) as client:
                    # 1. Categories (Shahmukhi & missing Roman)
                    cats_shah = await client.get(
                        "/api/v1/learning/categories?script=shahmukhi&limit=100"
                    )
                    assert cats_shah.status_code == 200
                    cat_ids = [item["id"] for item in cats_shah.json()["data"]]
                    assert str(cat_pub) in cat_ids
                    assert str(cat_draft) not in cat_ids

                    cats_roman = await client.get(
                        "/api/v1/learning/categories?script=roman&limit=100"
                    )
                    assert cats_roman.status_code == 200
                    pub_cat_roman = next(
                        item
                        for item in cats_roman.json()["data"]
                        if item["id"] == str(cat_pub)
                    )
                    assert pub_cat_roman["content"] is None

                    # 2. Alphabets (script-specific ordering + draft exclusion)
                    alpha_shah = await client.get(
                        f"/api/v1/learning/alphabets?script=shahmukhi&category_id={cat_pub}"
                    )
                    assert alpha_shah.status_code == 200
                    assert [
                        item["id"] for item in alpha_shah.json()["data"]
                    ] == [str(letter_alif), str(letter_bey)]

                    alpha_gurm = await client.get(
                        f"/api/v1/learning/alphabets?script=gurmukhi&category_id={cat_pub}"
                    )
                    assert alpha_gurm.status_code == 200
                    assert [
                        item["id"] for item in alpha_gurm.json()["data"]
                    ] == [str(letter_bey), str(letter_alif)]

                    # 3. Words (starting_letter_id filter + draft exclusion)
                    words_resp = await client.get(
                        f"/api/v1/learning/words?script=shahmukhi&category_id={cat_pub}"
                        f"&starting_letter_id={letter_bey}"
                    )
                    assert words_resp.status_code == 200
                    assert [item["id"] for item in words_resp.json()["data"]] == [str(word_pub)]

                    # 4. Word detail (consistent script + published sentences only + 404 on draft)
                    detail_shah = await client.get(
                        f"/api/v1/learning/words/{word_pub}?script=shahmukhi"
                    )
                    assert detail_shah.status_code == 200
                    detail_data = detail_shah.json()["data"]
                    assert detail_data["content"]["word_text"] == "سیب"
                    assert [s["id"] for s in detail_data["example_sentences"]] == [str(sent_pub)]
                    assert detail_data["example_sentences"][0]["content"]["sentence_text"] == (
                        "مٹھا سیب۔"
                    )

                    detail_roman = await client.get(
                        f"/api/v1/learning/words/{word_pub}?script=roman"
                    )
                    assert detail_roman.status_code == 200
                    assert detail_roman.json()["data"]["content"]["word_text"] == "Seb"
                    assert detail_roman.json()["data"]["example_sentences"][0]["content"] is None

                    draft_detail = await client.get(
                        f"/api/v1/learning/words/{word_draft}?script=shahmukhi"
                    )
                    assert draft_detail.status_code == 404

                    # 5. Public write methods remain rejected
                    post_resp = await client.post("/api/v1/learning/categories", json={})
                    assert post_resp.status_code == 405

                assert any("SET LOCAL ROLE anon" in stmt for stmt in executed_sql)
            finally:
                await outer_tx.rollback()
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _record_sql)
        await engine.dispose()


@pytest.mark.anyio
async def test_live_anon_role_resets_after_transaction_completion() -> None:
    test_db_url = os.environ["TEST_DATABASE_URL"]
    db_manager = DatabaseManager(Settings(database_url=test_db_url))

    try:
        async with db_manager.session_factory() as session:
            baseline_role = (await session.execute(text("SELECT current_user"))).scalar_one()
            await session.rollback()

            async with session.begin():
                await apply_anon_rls_context(session)
                tx_role = (await session.execute(text("SELECT current_user"))).scalar_one()
                assert tx_role == "anon"

            post_tx_role = (await session.execute(text("SELECT current_user"))).scalar_one()
            assert post_tx_role == baseline_role
    finally:
        await db_manager.dispose()
