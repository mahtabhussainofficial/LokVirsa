from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from app.core.exceptions import AppError
from app.db.session import apply_anon_rls_context, get_public_db_session
from app.modules.learning.models import (
    AlphabetLetter,
    DifficultyLevel,
    ExampleSentence,
    ExampleSentenceScript,
    LearningCategory,
    LearningCategoryScript,
    ReviewStatus,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.learning.repository import (
    get_published_word_detail,
    list_published_alphabets,
    list_published_categories,
    list_published_words,
)
from app.modules.learning.service import (
    get_alphabets,
    get_categories,
    get_word_detail,
    get_words,
)
from app.modules.profiles.models import PunjabiScript
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.anyio
async def test_apply_anon_rls_context_enforces_transaction_and_sets_anon_role() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = False

    with pytest.raises(RuntimeError, match="active transaction"):
        await apply_anon_rls_context(session)

    session.in_transaction.return_value = True
    await apply_anon_rls_context(session)

    session.execute.assert_awaited_once()
    assert str(session.execute.await_args.args[0]) == "SET LOCAL ROLE anon"


@pytest.mark.anyio
async def test_get_public_db_session_runs_inside_transaction_with_anon_role() -> None:
    tx_cm = AsyncMock()
    tx_cm.__aenter__.return_value = None
    tx_cm.__aexit__.return_value = False

    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True
    session.begin = MagicMock(return_value=tx_cm)

    gen = get_public_db_session(session=session)
    yielded = await gen.__anext__()
    assert yielded is session
    session.begin.assert_called_once()
    assert str(session.execute.await_args.args[0]) == "SET LOCAL ROLE anon"

    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()


@pytest.mark.anyio
async def test_repository_queries_use_published_filter_and_deterministic_order() -> None:
    session = AsyncMock(spec=AsyncSession)
    count_res = MagicMock()
    count_res.scalar_one.return_value = 0
    rows_res = MagicMock()
    rows_res.all.return_value = []
    session.execute.side_effect = [count_res, rows_res]

    items, total = await list_published_categories(
        session,
        script=PunjabiScript.GURMUKHI,
        difficulty_level=DifficultyLevel.BEGINNER,
        limit=10,
        offset=5,
    )
    assert items == []
    assert total == 0
    list_sql = str(session.execute.await_args_list[1].args[0])
    assert "learning_categories.is_published IS true" in list_sql
    assert "ORDER BY public.learning_categories.sort_order ASC" in list_sql

    session.reset_mock()
    session.execute.side_effect = [count_res, rows_res]
    await list_published_alphabets(
        session,
        script=PunjabiScript.SHAHMUKHI,
        category_id=UUID("550e8400-e29b-41d4-a716-446655440010"),
        difficulty_level=None,
        limit=20,
        offset=0,
    )
    alpha_sql = str(session.execute.await_args_list[1].args[0])
    assert "alphabet_letters.is_published IS true" in alpha_sql
    assert "alphabet_letter_scripts.is_published IS true" in alpha_sql
    assert "alphabet_letter_scripts.review_status =" in alpha_sql
    assert "letter_order ASC NULLS LAST" in alpha_sql

    # Verify LearningCategoryScript join requires is_published=true and review_status='approved'.
    assert "learning_category_scripts.is_published IS true" in list_sql
    assert "learning_category_scripts.review_status =" in list_sql

    # Verify VocabularyWordScript (both starting_letter_id inner join & outer join) and
    # ExampleSentenceScript joins enforce is_published=true and review_status='approved'.
    letter_id = UUID("550e8400-e29b-41d4-a716-446655440020")
    for filter_letter in (None, letter_id):
        session.reset_mock()
        session.execute.side_effect = [count_res, rows_res]
        await list_published_words(
            session,
            script=PunjabiScript.SHAHMUKHI,
            category_id=None,
            difficulty_level=None,
            starting_letter_id=filter_letter,
            limit=20,
            offset=0,
        )
        words_sql = str(session.execute.await_args_list[1].args[0])
        assert "vocabulary_word_scripts.is_published IS true" in words_sql
        assert "vocabulary_word_scripts.review_status =" in words_sql
        if filter_letter is not None:
            assert "JOIN public.vocabulary_word_scripts" in words_sql
            assert "LEFT OUTER JOIN public.vocabulary_word_scripts" not in words_sql

    session.reset_mock()
    word_res = MagicMock()
    word_res.first.return_value = (
        VocabularyWord(
            id=UUID("550e8400-e29b-41d4-a716-446655440030"),
            category_id=UUID("550e8400-e29b-41d4-a716-446655440010"),
            difficulty_level=DifficultyLevel.BEGINNER,
            english_meaning="Apple",
            is_published=True,
        ),
        None,
    )
    sent_res = MagicMock()
    sent_res.all.return_value = []
    session.execute.side_effect = [word_res, sent_res]
    await get_published_word_detail(
        session,
        word_id=UUID("550e8400-e29b-41d4-a716-446655440030"),
        script=PunjabiScript.SHAHMUKHI,
    )
    word_detail_sql = str(session.execute.await_args_list[0].args[0])
    sent_detail_sql = str(session.execute.await_args_list[1].args[0])
    assert "vocabulary_word_scripts.is_published IS true" in word_detail_sql
    assert "vocabulary_word_scripts.review_status =" in word_detail_sql
    assert "example_sentence_scripts.is_published IS true" in sent_detail_sql
    assert "example_sentence_scripts.review_status =" in sent_detail_sql


@pytest.mark.anyio
async def test_script_join_bound_values_exclude_draft_in_review_and_unpublished() -> None:
    session = AsyncMock(spec=AsyncSession)
    count_res = MagicMock()
    count_res.scalar_one.return_value = 0
    rows_res = MagicMock()
    rows_res.all.return_value = []
    session.execute.side_effect = [count_res, rows_res]

    await list_published_categories(
        session,
        script=PunjabiScript.SHAHMUKHI,
        difficulty_level=None,
        limit=20,
        offset=0,
    )
    stmt = session.execute.await_args_list[1].args[0]
    compiled_params = stmt.compile().params
    assert ReviewStatus.APPROVED in compiled_params.values()
    assert ReviewStatus.DRAFT not in compiled_params.values()
    assert ReviewStatus.IN_REVIEW not in compiled_params.values()


@pytest.mark.anyio
async def test_learning_services_handle_missing_translations_and_missing_word() -> None:
    session = AsyncMock(spec=AsyncSession)
    cat_id = UUID("550e8400-e29b-41d4-a716-446655440010")
    letter_id = UUID("550e8400-e29b-41d4-a716-446655440020")
    word_id = UUID("550e8400-e29b-41d4-a716-446655440030")
    sentence_id = UUID("550e8400-e29b-41d4-a716-446655440040")

    cat = LearningCategory(
        id=cat_id,
        slug="alphabets",
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        icon_path=None,
        is_published=True,
    )
    cat_script = LearningCategoryScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440011"),
        category_id=cat_id,
        script=PunjabiScript.ROMAN,
        title="Alphabets",
        description="Starter letters",
    )
    with patch(
        "app.modules.learning.service.list_published_categories",
        new=AsyncMock(return_value=([(cat, cat_script)], 1)),
    ):
        cats, meta = await get_categories(
            session,
            script=PunjabiScript.ROMAN,
            difficulty_level=None,
            limit=20,
            offset=0,
        )
    assert meta.total == 1
    assert cats[0].content is not None and cats[0].content.title == "Alphabets"

    letter = AlphabetLetter(
        id=letter_id,
        category_id=cat_id,
        ipa="/ɑː/",
        difficulty_level=DifficultyLevel.BEGINNER,
        audio_path=None,
        image_path=None,
        is_published=True,
    )
    with patch(
        "app.modules.learning.service.list_published_alphabets",
        new=AsyncMock(return_value=([(letter, None)], 1)),
    ):
        letters, _ = await get_alphabets(
            session,
            script=PunjabiScript.GURMUKHI,
            category_id=None,
            difficulty_level=None,
            limit=20,
            offset=0,
        )
    assert letters[0].content is None

    word = VocabularyWord(
        id=word_id,
        category_id=cat_id,
        difficulty_level=DifficultyLevel.BEGINNER,
        part_of_speech="noun",
        english_meaning="Apple",
        ipa="/seb/",
        audio_path=None,
        image_path=None,
        is_published=True,
    )
    word_script = VocabularyWordScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440031"),
        word_id=word_id,
        script=PunjabiScript.SHAHMUKHI,
        word_text="سیب",
        starting_letter_id=letter_id,
        pronunciation_note="Seb",
    )
    with patch(
        "app.modules.learning.service.list_published_words",
        new=AsyncMock(return_value=([(word, word_script)], 1)),
    ):
        words, _ = await get_words(
            session,
            script=PunjabiScript.SHAHMUKHI,
            category_id=None,
            difficulty_level=None,
            starting_letter_id=None,
            limit=20,
            offset=0,
        )
    assert words[0].content is not None and words[0].content.word_text == "سیب"

    sentence = ExampleSentence(
        id=sentence_id,
        word_id=word_id,
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        english_translation="This is a sweet apple.",
        audio_path=None,
        is_published=True,
    )
    sent_script = ExampleSentenceScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440041"),
        sentence_id=sentence_id,
        script=PunjabiScript.SHAHMUKHI,
        sentence_text="ایہہ مٹھا سیب اے۔",
        pronunciation_note=None,
    )
    with patch(
        "app.modules.learning.service.get_published_word_detail",
        new=AsyncMock(return_value=(word, word_script, [(sentence, sent_script)])),
    ):
        detail = await get_word_detail(session, word_id=word_id, script=PunjabiScript.SHAHMUKHI)
    assert len(detail.example_sentences) == 1
    assert detail.example_sentences[0].content is not None

    with (
        patch(
            "app.modules.learning.service.get_published_word_detail",
            new=AsyncMock(return_value=None),
        ),
        pytest.raises(AppError) as exc_info,
    ):
        await get_word_detail(session, word_id=word_id, script=PunjabiScript.SHAHMUKHI)
    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "WORD_NOT_FOUND"
    assert isinstance(SimpleNamespace(), SimpleNamespace)
