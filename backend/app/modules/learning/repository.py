from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.learning.lesson_models import Lesson, LessonScript, LessonStep, LessonStepType
from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    DifficultyLevel,
    ExampleSentence,
    ExampleSentenceScript,
    LearningCategory,
    LearningCategoryScript,
    ReviewStatus,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.profiles.models import PunjabiScript


def _published_script_cond(
    script_model: Any,
    fk_col: Any,
    parent_id: Any,
    script: PunjabiScript,
) -> ColumnElement[bool]:
    """Return join condition matching an approved, published script translation."""
    return and_(
        fk_col == parent_id,
        script_model.script == script,
        script_model.is_published.is_(True),
        script_model.review_status == ReviewStatus.APPROVED,
    )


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
            _published_script_cond(
                LearningCategoryScript,
                LearningCategoryScript.category_id,
                LearningCategory.id,
                script,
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
            _published_script_cond(
                AlphabetLetterScript,
                AlphabetLetterScript.letter_id,
                AlphabetLetter.id,
                script,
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

    script_join_cond = _published_script_cond(
        VocabularyWordScript,
        VocabularyWordScript.word_id,
        VocabularyWord.id,
        script,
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
            _published_script_cond(
                VocabularyWordScript,
                VocabularyWordScript.word_id,
                VocabularyWord.id,
                script,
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
            _published_script_cond(
                ExampleSentenceScript,
                ExampleSentenceScript.sentence_id,
                ExampleSentence.id,
                script,
            ),
        )
        .where(ExampleSentence.word_id == word_id, ExampleSentence.is_published.is_(True))
        .order_by(ExampleSentence.sort_order.asc(), ExampleSentence.id.asc())
    )
    sentence_rows = list((await session.execute(sentences_stmt)).all())
    return word_row[0], word_row[1], [(row[0], row[1]) for row in sentence_rows]


LessonStepDetailRow = tuple[
    LessonStep,
    AlphabetLetter | None,
    AlphabetLetterScript | None,
    VocabularyWord | None,
    VocabularyWordScript | None,
    ExampleSentence | None,
    ExampleSentenceScript | None,
]


async def list_published_lessons(
    session: AsyncSession,
    *,
    script: PunjabiScript,
    category_id: UUID | None,
    difficulty_level: DifficultyLevel | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[Lesson, LessonScript | None]], int]:
    """Fetch published lessons with optional category/difficulty filters and total count."""
    filters = [Lesson.is_published.is_(True)]
    if category_id is not None:
        filters.append(Lesson.category_id == category_id)
    if difficulty_level is not None:
        filters.append(Lesson.difficulty_level == difficulty_level)

    total_stmt = select(func.count(Lesson.id)).where(*filters)
    total = int((await session.execute(total_stmt)).scalar_one())

    stmt = (
        select(Lesson, LessonScript)
        .outerjoin(
            LessonScript,
            _published_script_cond(
                LessonScript,
                LessonScript.lesson_id,
                Lesson.id,
                script,
            ),
        )
        .where(*filters)
        .order_by(Lesson.category_id.asc(), Lesson.sort_order.asc(), Lesson.id.asc())
        .limit(limit)
        .offset(offset)
    )
    rows = list((await session.execute(stmt)).all())
    return [(row[0], row[1]) for row in rows], total


async def get_published_lesson_detail(
    session: AsyncSession,
    *,
    lesson_id: UUID,
    script: PunjabiScript,
) -> tuple[Lesson, LessonScript | None, list[LessonStepDetailRow]] | None:
    """Fetch a published lesson and its ordered published-target steps in two queries."""
    lesson_stmt = (
        select(Lesson, LessonScript)
        .outerjoin(
            LessonScript,
            _published_script_cond(
                LessonScript,
                LessonScript.lesson_id,
                Lesson.id,
                script,
            ),
        )
        .where(Lesson.id == lesson_id, Lesson.is_published.is_(True))
    )
    lesson_row = (await session.execute(lesson_stmt)).first()
    if lesson_row is None:
        return None

    steps_stmt = (
        select(
            LessonStep,
            AlphabetLetter,
            AlphabetLetterScript,
            VocabularyWord,
            VocabularyWordScript,
            ExampleSentence,
            ExampleSentenceScript,
        )
        .outerjoin(
            AlphabetLetter,
            and_(
                AlphabetLetter.id == LessonStep.letter_id,
                AlphabetLetter.is_published.is_(True),
            ),
        )
        .outerjoin(
            AlphabetLetterScript,
            _published_script_cond(
                AlphabetLetterScript,
                AlphabetLetterScript.letter_id,
                AlphabetLetter.id,
                script,
            ),
        )
        .outerjoin(
            VocabularyWord,
            and_(
                VocabularyWord.id == LessonStep.word_id,
                VocabularyWord.is_published.is_(True),
            ),
        )
        .outerjoin(
            VocabularyWordScript,
            _published_script_cond(
                VocabularyWordScript,
                VocabularyWordScript.word_id,
                VocabularyWord.id,
                script,
            ),
        )
        .outerjoin(
            ExampleSentence,
            and_(
                ExampleSentence.id == LessonStep.sentence_id,
                ExampleSentence.is_published.is_(True),
            ),
        )
        .outerjoin(
            ExampleSentenceScript,
            _published_script_cond(
                ExampleSentenceScript,
                ExampleSentenceScript.sentence_id,
                ExampleSentence.id,
                script,
            ),
        )
        .where(
            LessonStep.lesson_id == lesson_id,
            or_(
                and_(
                    LessonStep.step_type == LessonStepType.LETTER_INTRO,
                    AlphabetLetter.id.is_not(None),
                ),
                and_(
                    LessonStep.step_type == LessonStepType.WORD_CARD,
                    VocabularyWord.id.is_not(None),
                ),
                and_(
                    LessonStep.step_type == LessonStepType.SENTENCE_PRACTICE,
                    ExampleSentence.id.is_not(None),
                ),
            ),
        )
        .order_by(LessonStep.step_order.asc(), LessonStep.id.asc())
    )
    step_rows = list((await session.execute(steps_stmt)).all())
    return (
        lesson_row[0],
        lesson_row[1],
        [
            (row[0], row[1], row[2], row[3], row[4], row[5], row[6])
            for row in step_rows
        ],
    )
