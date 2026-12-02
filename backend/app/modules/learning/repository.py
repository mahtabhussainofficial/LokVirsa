from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    DifficultyLevel,
    ExampleSentence,
    ExampleSentenceScript,
    LearningCategory,
    LearningCategoryScript,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.profiles.models import PunjabiScript


async def list_published_categories(
    session: AsyncSession,
    *,
    script: PunjabiScript,
    difficulty_level: DifficultyLevel | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[LearningCategory, LearningCategoryScript | None]], int]:
    """Fetch published categories with optional script localization and total count."""
    filters = [LearningCategory.is_published.is_(True)]
    if difficulty_level is not None:
        filters.append(LearningCategory.difficulty_level == difficulty_level)

    total_stmt = select(func.count(LearningCategory.id)).where(*filters)
    total = int((await session.execute(total_stmt)).scalar_one())

    stmt = (
        select(LearningCategory, LearningCategoryScript)
        .outerjoin(
            LearningCategoryScript,
            and_(
                LearningCategoryScript.category_id == LearningCategory.id,
                LearningCategoryScript.script == script,
            ),
        )
        .where(*filters)
        .order_by(LearningCategory.sort_order.asc(), LearningCategory.id.asc())
        .limit(limit)
        .offset(offset)
    )
    rows = list((await session.execute(stmt)).all())
    return [(row[0], row[1]) for row in rows], total


async def list_published_alphabets(
    session: AsyncSession,
    *,
    script: PunjabiScript,
    category_id: UUID | None,
    difficulty_level: DifficultyLevel | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[AlphabetLetter, AlphabetLetterScript | None]], int]:
    """Fetch published alphabet letters ordered deterministically for the given script."""
    filters = [AlphabetLetter.is_published.is_(True)]
    if category_id is not None:
        filters.append(AlphabetLetter.category_id == category_id)
    if difficulty_level is not None:
        filters.append(AlphabetLetter.difficulty_level == difficulty_level)

    total_stmt = select(func.count(AlphabetLetter.id)).where(*filters)
    total = int((await session.execute(total_stmt)).scalar_one())

    stmt = (
        select(AlphabetLetter, AlphabetLetterScript)
        .outerjoin(
            AlphabetLetterScript,
            and_(
                AlphabetLetterScript.letter_id == AlphabetLetter.id,
                AlphabetLetterScript.script == script,
            ),
        )
        .where(*filters)
        .order_by(
            AlphabetLetterScript.letter_order.asc().nulls_last(),
            AlphabetLetter.created_at.asc(),
            AlphabetLetter.id.asc(),
        )
        .limit(limit)
        .offset(offset)
    )
    rows = list((await session.execute(stmt)).all())
    return [(row[0], row[1]) for row in rows], total


async def list_published_words(
    session: AsyncSession,
    *,
    script: PunjabiScript,
    category_id: UUID | None,
    difficulty_level: DifficultyLevel | None,
    starting_letter_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[VocabularyWord, VocabularyWordScript | None]], int]:
    """Fetch published vocabulary words with optional category, difficulty, and letter filters."""
    filters = [VocabularyWord.is_published.is_(True)]
    if category_id is not None:
        filters.append(VocabularyWord.category_id == category_id)
    if difficulty_level is not None:
        filters.append(VocabularyWord.difficulty_level == difficulty_level)

    script_join_cond = and_(
        VocabularyWordScript.word_id == VocabularyWord.id,
        VocabularyWordScript.script == script,
    )

    if starting_letter_id is not None:
        total_stmt = (
            select(func.count(VocabularyWord.id))
            .join(VocabularyWordScript, script_join_cond)
            .where(*filters, VocabularyWordScript.starting_letter_id == starting_letter_id)
        )
        stmt = (
            select(VocabularyWord, VocabularyWordScript)
            .join(VocabularyWordScript, script_join_cond)
            .where(*filters, VocabularyWordScript.starting_letter_id == starting_letter_id)
            .order_by(VocabularyWord.created_at.asc(), VocabularyWord.id.asc())
            .limit(limit)
            .offset(offset)
        )
    else:
        total_stmt = select(func.count(VocabularyWord.id)).where(*filters)
        stmt = (
            select(VocabularyWord, VocabularyWordScript)
            .outerjoin(VocabularyWordScript, script_join_cond)
            .where(*filters)
            .order_by(VocabularyWord.created_at.asc(), VocabularyWord.id.asc())
            .limit(limit)
            .offset(offset)
        )

    total = int((await session.execute(total_stmt)).scalar_one())
    rows = list((await session.execute(stmt)).all())
    return [(row[0], row[1]) for row in rows], total


async def get_published_word_detail(
    session: AsyncSession,
    *,
    word_id: UUID,
    script: PunjabiScript,
) -> tuple[
    VocabularyWord,
    VocabularyWordScript | None,
    list[tuple[ExampleSentence, ExampleSentenceScript | None]],
] | None:
    """Fetch a published word and its published example sentences in two batched queries."""
    word_stmt = (
        select(VocabularyWord, VocabularyWordScript)
        .outerjoin(
            VocabularyWordScript,
            and_(
                VocabularyWordScript.word_id == VocabularyWord.id,
                VocabularyWordScript.script == script,
            ),
        )
        .where(VocabularyWord.id == word_id, VocabularyWord.is_published.is_(True))
    )
    word_row = (await session.execute(word_stmt)).first()
    if word_row is None:
        return None

    sentences_stmt = (
        select(ExampleSentence, ExampleSentenceScript)
        .outerjoin(
            ExampleSentenceScript,
            and_(
                ExampleSentenceScript.sentence_id == ExampleSentence.id,
                ExampleSentenceScript.script == script,
            ),
        )
        .where(ExampleSentence.word_id == word_id, ExampleSentence.is_published.is_(True))
        .order_by(ExampleSentence.sort_order.asc(), ExampleSentence.id.asc())
    )
    sentence_rows = list((await session.execute(sentences_stmt)).all())
    return word_row[0], word_row[1], [(row[0], row[1]) for row in sentence_rows]
