from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.responses import PaginationMeta
from app.modules.learning.models import DifficultyLevel
from app.modules.learning.repository import (
    get_published_word_detail,
    list_published_alphabets,
    list_published_categories,
    list_published_words,
)
from app.modules.learning.schemas import (
    AlphabetLetterResponse,
    AlphabetScriptContent,
    CategoryScriptContent,
    ExampleSentenceResponse,
    ExampleSentenceScriptContent,
    LearningCategoryResponse,
    VocabularyWordDetailResponse,
    VocabularyWordSummaryResponse,
    WordScriptContent,
)
from app.modules.profiles.models import PunjabiScript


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
        AlphabetLetterResponse(
            id=letter.id,
            category_id=letter.category_id,
            ipa=letter.ipa,
            difficulty_level=letter.difficulty_level,
            audio_path=letter.audio_path,
            image_path=letter.image_path,
            content=(
                AlphabetScriptContent.model_validate(letter_script) if letter_script else None
            ),
        )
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
        VocabularyWordSummaryResponse(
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
        ExampleSentenceResponse(
            id=sentence.id,
            difficulty_level=sentence.difficulty_level,
            sort_order=sentence.sort_order,
            english_translation=sentence.english_translation,
            audio_path=sentence.audio_path,
            content=(
                ExampleSentenceScriptContent.model_validate(sent_script) if sent_script else None
            ),
        )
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
