from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.responses import PaginationMeta
from app.modules.learning.lesson_models import LessonScript, LessonStepType
from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    DifficultyLevel,
    ExampleSentence,
    ExampleSentenceScript,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.learning.repository import (
    get_published_lesson_detail,
    get_published_word_detail,
    list_published_alphabets,
    list_published_categories,
    list_published_lessons,
    list_published_words,
)
from app.modules.learning.schemas import (
    AlphabetLetterResponse,
    AlphabetScriptContent,
    CategoryScriptContent,
    ExampleSentenceResponse,
    ExampleSentenceScriptContent,
    LearningCategoryResponse,
    LessonDetailResponse,
    LessonScriptContent,
    LessonStepResponse,
    LessonSummaryResponse,
    VocabularyWordDetailResponse,
    VocabularyWordSummaryResponse,
    WordScriptContent,
)
from app.modules.profiles.models import PunjabiScript


def _build_letter_response(
    letter: AlphabetLetter,
    letter_script: AlphabetLetterScript | None,
) -> AlphabetLetterResponse:
    return AlphabetLetterResponse(
        id=letter.id,
        category_id=letter.category_id,
        ipa=letter.ipa,
        difficulty_level=letter.difficulty_level,
        audio_path=letter.audio_path,
        image_path=letter.image_path,
        content=AlphabetScriptContent.model_validate(letter_script) if letter_script else None,
    )


def _build_word_summary_response(
    word: VocabularyWord,
    word_script: VocabularyWordScript | None,
) -> VocabularyWordSummaryResponse:
    return VocabularyWordSummaryResponse(
        id=word.id,
        category_id=word.category_id,
        difficulty_level=word.difficulty_level,
        part_of_speech=word.part_of_speech,
        english_meaning=word.english_meaning,
        ipa=word.ipa,
        audio_path=word.audio_path,
        image_path=word.image_path,
        content=WordScriptContent.model_validate(word_script) if word_script else None,
    )


def _build_sentence_response(
    sentence: ExampleSentence,
    sent_script: ExampleSentenceScript | None,
) -> ExampleSentenceResponse:
    return ExampleSentenceResponse(
        id=sentence.id,
        difficulty_level=sentence.difficulty_level,
        sort_order=sentence.sort_order,
        english_translation=sentence.english_translation,
        audio_path=sentence.audio_path,
        content=ExampleSentenceScriptContent.model_validate(sent_script) if sent_script else None,
    )


def _build_lesson_script_content(lesson_script: LessonScript | None) -> LessonScriptContent | None:
    return LessonScriptContent.model_validate(lesson_script) if lesson_script else None


async def get_categories(
    session: AsyncSession,
    *,
    script: PunjabiScript,
    difficulty_level: DifficultyLevel | None,
    limit: int,
    offset: int,
) -> tuple[list[LearningCategoryResponse], PaginationMeta]:
    """Return paginated published learning categories for the requested script."""
    rows, total = await list_published_categories(
        session,
        script=script,
        difficulty_level=difficulty_level,
        limit=limit,
        offset=offset,
    )
    items = [
        LearningCategoryResponse(
            id=cat.id,
            slug=cat.slug,
            difficulty_level=cat.difficulty_level,
            sort_order=cat.sort_order,
            icon_path=cat.icon_path,
            content=CategoryScriptContent.model_validate(cat_script) if cat_script else None,
        )
        for cat, cat_script in rows
    ]
    return items, PaginationMeta(limit=limit, offset=offset, total=total)


async def get_alphabets(
    session: AsyncSession,
    *,
    script: PunjabiScript,
    category_id: UUID | None,
    difficulty_level: DifficultyLevel | None,
    limit: int,
    offset: int,
) -> tuple[list[AlphabetLetterResponse], PaginationMeta]:
    """Return paginated published alphabet letters for the requested script."""
    rows, total = await list_published_alphabets(
        session,
        script=script,
        category_id=category_id,
        difficulty_level=difficulty_level,
        limit=limit,
        offset=offset,
    )
    items = [
        _build_letter_response(letter, letter_script)
        for letter, letter_script in rows
    ]
    return items, PaginationMeta(limit=limit, offset=offset, total=total)


async def get_words(
    session: AsyncSession,
    *,
    script: PunjabiScript,
    category_id: UUID | None,
    difficulty_level: DifficultyLevel | None,
    starting_letter_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[VocabularyWordSummaryResponse], PaginationMeta]:
    """Return paginated published vocabulary words for the requested script."""
    rows, total = await list_published_words(
        session,
        script=script,
        category_id=category_id,
        difficulty_level=difficulty_level,
        starting_letter_id=starting_letter_id,
        limit=limit,
        offset=offset,
    )
    items = [
        _build_word_summary_response(word, word_script)
        for word, word_script in rows
    ]
    return items, PaginationMeta(limit=limit, offset=offset, total=total)


async def get_word_detail(
    session: AsyncSession,
    *,
    word_id: UUID,
    script: PunjabiScript,
) -> VocabularyWordDetailResponse:
    """Return a published vocabulary word with its published example sentences or raise 404."""
    detail = await get_published_word_detail(session, word_id=word_id, script=script)
    if detail is None:
        raise AppError(
            code="WORD_NOT_FOUND",
            message="Vocabulary word not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    word, word_script, sentence_rows = detail
    sentences = [
        _build_sentence_response(sentence, sent_script)
        for sentence, sent_script in sentence_rows
    ]

    return VocabularyWordDetailResponse(
        id=word.id,
        category_id=word.category_id,
        difficulty_level=word.difficulty_level,
        part_of_speech=word.part_of_speech,
        english_meaning=word.english_meaning,
        ipa=word.ipa,
        audio_path=word.audio_path,
        image_path=word.image_path,
        content=WordScriptContent.model_validate(word_script) if word_script else None,
        example_sentences=sentences,
    )


async def get_lessons(
    session: AsyncSession,
    *,
    script: PunjabiScript,
    category_id: UUID | None,
    difficulty_level: DifficultyLevel | None,
    limit: int,
    offset: int,
) -> tuple[list[LessonSummaryResponse], PaginationMeta]:
    """Return paginated published lessons for the requested script."""
    rows, total = await list_published_lessons(
        session,
        script=script,
        category_id=category_id,
        difficulty_level=difficulty_level,
        limit=limit,
        offset=offset,
    )
    items = [
        LessonSummaryResponse(
            id=lesson.id,
            category_id=lesson.category_id,
            slug=lesson.slug,
            difficulty_level=lesson.difficulty_level,
            sort_order=lesson.sort_order,
            estimated_minutes=lesson.estimated_minutes,
            content=_build_lesson_script_content(lesson_script),
        )
        for lesson, lesson_script in rows
    ]
    return items, PaginationMeta(limit=limit, offset=offset, total=total)


async def get_lesson_detail(
    session: AsyncSession,
    *,
    lesson_id: UUID,
    script: PunjabiScript,
) -> LessonDetailResponse:
    """Return a published lesson with ordered published-target steps or raise 404."""
    detail = await get_published_lesson_detail(session, lesson_id=lesson_id, script=script)
    if detail is None:
        raise AppError(
            code="LESSON_NOT_FOUND",
            message="Lesson not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    lesson, lesson_script, step_rows = detail
    steps: list[LessonStepResponse] = []
    for (
        step,
        letter,
        letter_script,
        word,
        word_script,
        sentence,
        sentence_script,
    ) in step_rows:
        letter_resp = (
            _build_letter_response(letter, letter_script)
            if step.step_type == LessonStepType.LETTER_INTRO and letter is not None
            else None
        )
        word_resp = (
            _build_word_summary_response(word, word_script)
            if step.step_type == LessonStepType.WORD_CARD and word is not None
            else None
        )
        sentence_resp = (
            _build_sentence_response(sentence, sentence_script)
            if step.step_type == LessonStepType.SENTENCE_PRACTICE and sentence is not None
            else None
        )
        steps.append(
            LessonStepResponse(
                id=step.id,
                step_order=step.step_order,
                step_type=step.step_type,
                letter=letter_resp,
                word=word_resp,
                sentence=sentence_resp,
            )
        )

    return LessonDetailResponse(
        id=lesson.id,
        category_id=lesson.category_id,
        slug=lesson.slug,
        difficulty_level=lesson.difficulty_level,
        sort_order=lesson.sort_order,
        estimated_minutes=lesson.estimated_minutes,
        content=_build_lesson_script_content(lesson_script),
        steps=steps,
    )
