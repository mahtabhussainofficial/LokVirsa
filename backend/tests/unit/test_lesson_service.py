from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from app.core.exceptions import AppError
from app.modules.learning.lesson_models import Lesson, LessonScript, LessonStep, LessonStepType
from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    DifficultyLevel,
    ExampleSentence,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.learning.repository import (
    get_published_lesson_detail,
    list_published_lessons,
)
from app.modules.learning.service import get_lesson_detail, get_lessons
from app.modules.profiles.models import PunjabiScript
from sqlalchemy.ext.asyncio import AsyncSession

CAT_ID = UUID("550e8400-e29b-41d4-a716-446655440010")
LESSON_ID = UUID("550e8400-e29b-41d4-a716-446655440500")
LETTER_ID = UUID("550e8400-e29b-41d4-a716-446655440020")
WORD_ID = UUID("550e8400-e29b-41d4-a716-446655440030")
SENTENCE_ID = UUID("550e8400-e29b-41d4-a716-446655440040")


@pytest.mark.anyio
async def test_lesson_repository_queries_enforce_published_and_no_n_plus_one() -> None:
    session = AsyncMock(spec=AsyncSession)
    count_res = MagicMock()
    count_res.scalar_one.return_value = 0
    rows_res = MagicMock()
    rows_res.all.return_value = []
    session.execute.side_effect = [count_res, rows_res]

    items, total = await list_published_lessons(
        session,
        script=PunjabiScript.GURMUKHI,
        category_id=CAT_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        limit=10,
        offset=5,
    )
    assert items == []
    assert total == 0
    assert session.execute.await_count == 2

    count_sql = str(session.execute.await_args_list[0].args[0])
    list_sql = str(session.execute.await_args_list[1].args[0])
    assert "lessons.is_published IS true" in count_sql
    assert "lessons.is_published IS true" in list_sql
    assert (
        "ORDER BY public.lessons.category_id ASC, "
        "public.lessons.sort_order ASC, public.lessons.id ASC"
    ) in list_sql

    session.reset_mock()
    lesson_res = MagicMock()
    lesson_res.first.return_value = (
        Lesson(
            id=LESSON_ID,
            category_id=CAT_ID,
            slug="intro-alif",
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=1,
            estimated_minutes=5,
            is_published=True,
        ),
        None,
    )
    steps_res = MagicMock()
    steps_res.all.return_value = []
    session.execute.side_effect = [lesson_res, steps_res]

    detail = await get_published_lesson_detail(
        session,
        lesson_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
    )
    assert detail is not None
    # Exactly 2 queries: 1 for lesson + script, 1 batched query for all steps + targets.
    assert session.execute.await_count == 2

    lesson_sql = str(session.execute.await_args_list[0].args[0])
    steps_sql = str(session.execute.await_args_list[1].args[0])
    assert "lessons.is_published IS true" in lesson_sql
    assert "lesson_scripts.is_published IS true" in lesson_sql
    assert "lesson_scripts.review_status =" in lesson_sql
    assert "alphabet_letters.is_published IS true" in steps_sql
    assert "alphabet_letter_scripts.is_published IS true" in steps_sql
    assert "alphabet_letter_scripts.review_status =" in steps_sql
    assert "vocabulary_words.is_published IS true" in steps_sql
    assert "vocabulary_word_scripts.is_published IS true" in steps_sql
    assert "vocabulary_word_scripts.review_status =" in steps_sql
    assert "example_sentences.is_published IS true" in steps_sql
    assert "example_sentence_scripts.is_published IS true" in steps_sql
    assert "example_sentence_scripts.review_status =" in steps_sql
    assert "ORDER BY public.lesson_steps.step_order ASC, public.lesson_steps.id ASC" in steps_sql

    assert "lesson_scripts.is_published IS true" in list_sql
    assert "lesson_scripts.review_status =" in list_sql


@pytest.mark.anyio
async def test_lesson_services_map_all_step_types_missing_scripts_and_404() -> None:
    session = AsyncMock(spec=AsyncSession)
    lesson = Lesson(
        id=LESSON_ID,
        category_id=CAT_ID,
        slug="intro-alif",
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        estimated_minutes=5,
        is_published=True,
    )
    lesson_script = LessonScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440501"),
        lesson_id=LESSON_ID,
        script=PunjabiScript.ROMAN,
        title="First Lesson",
        summary="Learn Alif and Seb",
    )

    with patch(
        "app.modules.learning.service.list_published_lessons",
        new=AsyncMock(return_value=([(lesson, None)], 1)),
    ):
        lessons, meta = await get_lessons(
            session,
            script=PunjabiScript.GURMUKHI,
            category_id=None,
            difficulty_level=None,
            limit=20,
            offset=0,
        )
    assert meta.total == 1
    assert lessons[0].content is None

    letter = AlphabetLetter(
        id=LETTER_ID,
        category_id=CAT_ID,
        ipa="/ɑː/",
        difficulty_level=DifficultyLevel.BEGINNER,
        audio_path=None,
        image_path=None,
        is_published=True,
    )
    letter_script = AlphabetLetterScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440021"),
        letter_id=LETTER_ID,
        script=PunjabiScript.ROMAN,
        character="A",
        letter_name="Alif",
        letter_order=1,
        pronunciation_note=None,
    )
    word = VocabularyWord(
        id=WORD_ID,
        category_id=CAT_ID,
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
        word_id=WORD_ID,
        script=PunjabiScript.ROMAN,
        word_text="Seb",
        starting_letter_id=LETTER_ID,
        pronunciation_note=None,
    )
    sentence = ExampleSentence(
        id=SENTENCE_ID,
        word_id=WORD_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        english_translation="Sweet apple.",
        audio_path=None,
        is_published=True,
    )
    # Intentionally omit ExampleSentenceScript to verify null content inside step.
    step_rows = [
        (
            LessonStep(
                id=UUID("550e8400-e29b-41d4-a716-446655440511"),
                lesson_id=LESSON_ID,
                step_order=1,
                step_type=LessonStepType.LETTER_INTRO,
                letter_id=LETTER_ID,
            ),
            letter,
            letter_script,
            None,
            None,
            None,
            None,
        ),
        (
            LessonStep(
                id=UUID("550e8400-e29b-41d4-a716-446655440512"),
                lesson_id=LESSON_ID,
                step_order=2,
                step_type=LessonStepType.WORD_CARD,
                word_id=WORD_ID,
            ),
            None,
            None,
            word,
            word_script,
            None,
            None,
        ),
        (
            LessonStep(
                id=UUID("550e8400-e29b-41d4-a716-446655440513"),
                lesson_id=LESSON_ID,
                step_order=3,
                step_type=LessonStepType.SENTENCE_PRACTICE,
                sentence_id=SENTENCE_ID,
            ),
            None,
            None,
            None,
            None,
            sentence,
            None,
        ),
    ]
    with patch(
        "app.modules.learning.service.get_published_lesson_detail",
        new=AsyncMock(return_value=(lesson, lesson_script, step_rows)),
    ):
        detail = await get_lesson_detail(session, lesson_id=LESSON_ID, script=PunjabiScript.ROMAN)

    assert detail.content is not None and detail.content.title == "First Lesson"
    assert [s.step_order for s in detail.steps] == [1, 2, 3]
    assert detail.steps[0].letter is not None and detail.steps[0].letter.content is not None
    assert detail.steps[1].word is not None and detail.steps[1].word.content is not None
    assert detail.steps[2].sentence is not None and detail.steps[2].sentence.content is None

    with (
        patch(
            "app.modules.learning.service.get_published_lesson_detail",
            new=AsyncMock(return_value=None),
        ),
        pytest.raises(AppError) as exc_info,
    ):
        await get_lesson_detail(session, lesson_id=LESSON_ID, script=PunjabiScript.ROMAN)
    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "LESSON_NOT_FOUND"
