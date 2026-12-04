from dataclasses import dataclass
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.learning.lesson_models import (
    Lesson,
    LessonScript,
    LessonStep,
    LessonStepType,
)
from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    ExampleSentence,
    ExampleSentenceScript,
    LearningCategory,
    LearningCategoryScript,
    ReviewStatus,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.learning.seed.validator import SeedDataset

LOKVIRSA_SEED_NAMESPACE = UUID("b4d2e5c1-7f4e-4b3a-9c8d-1a2b3c4d5e6f")


def deterministic_seed_uuid(logical_key: str) -> UUID:
    """Return a deterministic UUIDv5 for a stable seed logical_key."""
    return uuid5(LOKVIRSA_SEED_NAMESPACE, logical_key)


@dataclass(frozen=True)
class SeedResult:
    """Summary of records processed and newly inserted during a seed run."""

    categories_inserted: int
    category_scripts_inserted: int
    alphabets_inserted: int
    alphabet_scripts_inserted: int
    words_inserted: int
    word_scripts_inserted: int
    sentences_inserted: int
    sentence_scripts_inserted: int
    needs_review_items: int
    lessons_inserted: int = 0
    lesson_scripts_inserted: int = 0
    lesson_steps_inserted: int = 0


def count_items_needing_review(dataset: SeedDataset) -> int:
    """Count total seed entities flagged with needs_review=True."""
    sentence_reviews = sum(
        1 for word in dataset.vocabulary for sentence in word.sentences if sentence.needs_review
    )
    return (
        sum(1 for c in dataset.categories if c.needs_review)
        + sum(1 for a in dataset.alphabets if a.needs_review)
        + sum(1 for w in dataset.vocabulary if w.needs_review)
        + sentence_reviews
        + sum(1 for lesson in dataset.lessons if lesson.needs_review)
    )


async def seed_learning_dataset(
    session: AsyncSession,
    dataset: SeedDataset,
) -> SeedResult:
    """Idempotently insert validated learning seed records with is_published=False.

    Uses PostgreSQL INSERT ... ON CONFLICT DO NOTHING so existing or manually
    edited records are never overwritten. Must execute inside an active transaction.
    """
    if not session.in_transaction():
        raise RuntimeError("seed_learning_dataset must run inside an active transaction.")

    categories_inserted = 0
    category_scripts_inserted = 0
    alphabets_inserted = 0
    alphabet_scripts_inserted = 0
    words_inserted = 0
    word_scripts_inserted = 0
    sentences_inserted = 0
    sentence_scripts_inserted = 0
    lessons_inserted = 0
    lesson_scripts_inserted = 0
    lesson_steps_inserted = 0

    for cat in dataset.categories:
        cat_id = deterministic_seed_uuid(cat.logical_key)
        res = await session.execute(
            pg_insert(LearningCategory)
            .values(
                id=cat_id,
                slug=cat.slug,
                difficulty_level=cat.difficulty_level,
                sort_order=cat.sort_order,
                icon_path=cat.icon_path,
                is_published=False,
            )
            .on_conflict_do_nothing()
        )
        categories_inserted += int(res.rowcount or 0)

    slugs = [cat.slug for cat in dataset.categories]
    slug_rows = (
        await session.execute(
            select(LearningCategory.slug, LearningCategory.id).where(
                LearningCategory.slug.in_(slugs)
            )
        )
    ).all()
    category_id_by_slug: dict[str, UUID] = {row[0]: row[1] for row in slug_rows}

    for cat in dataset.categories:
        resolved_cat_id = category_id_by_slug[cat.slug]
        for script, script_data in cat.scripts.items():
            script_id = deterministic_seed_uuid(f"{cat.logical_key}:script:{script.value}")
            res = await session.execute(
                pg_insert(LearningCategoryScript)
                .values(
                    id=script_id,
                    category_id=resolved_cat_id,
                    script=script,
                    title=script_data.title,
                    description=script_data.description,
                )
                .on_conflict_do_nothing()
            )
            category_scripts_inserted += int(res.rowcount or 0)

    letter_id_by_key: dict[str, UUID] = {}
    for letter in dataset.alphabets:
        letter_id = deterministic_seed_uuid(letter.logical_key)
        letter_id_by_key[letter.logical_key] = letter_id
        res = await session.execute(
            pg_insert(AlphabetLetter)
            .values(
                id=letter_id,
                category_id=category_id_by_slug[letter.category_slug],
                ipa=letter.ipa,
                difficulty_level=letter.difficulty_level,
                is_published=False,
            )
            .on_conflict_do_nothing()
        )
        alphabets_inserted += int(res.rowcount or 0)

        for script, script_data in letter.scripts.items():
            script_id = deterministic_seed_uuid(f"{letter.logical_key}:script:{script.value}")
            s_res = await session.execute(
                pg_insert(AlphabetLetterScript)
                .values(
                    id=script_id,
                    letter_id=letter_id,
                    script=script,
                    character=script_data.character,
                    letter_name=script_data.letter_name,
                    letter_order=script_data.letter_order,
                    pronunciation_note=script_data.pronunciation_note,
                )
                .on_conflict_do_nothing()
            )
            alphabet_scripts_inserted += int(s_res.rowcount or 0)

    word_id_by_key: dict[str, UUID] = {}
    sentence_id_by_key: dict[str, UUID] = {}
    for word in dataset.vocabulary:
        word_id = deterministic_seed_uuid(word.logical_key)
        word_id_by_key[word.logical_key] = word_id
        res = await session.execute(
            pg_insert(VocabularyWord)
            .values(
                id=word_id,
                category_id=category_id_by_slug[word.category_slug],
                difficulty_level=word.difficulty_level,
                part_of_speech=word.part_of_speech,
                english_meaning=word.english_meaning,
                ipa=word.ipa,
                is_published=False,
            )
            .on_conflict_do_nothing()
        )
        words_inserted += int(res.rowcount or 0)

        for script, word_script in word.scripts.items():
            script_id = deterministic_seed_uuid(f"{word.logical_key}:script:{script.value}")
            starting_letter_id = (
                letter_id_by_key[word_script.starting_letter_key]
                if word_script.starting_letter_key is not None
                else None
            )
            w_res = await session.execute(
                pg_insert(VocabularyWordScript)
                .values(
                    id=script_id,
                    word_id=word_id,
                    script=script,
                    word_text=word_script.word_text,
                    starting_letter_id=starting_letter_id,
                    pronunciation_note=word_script.pronunciation_note,
                )
                .on_conflict_do_nothing()
            )
            word_scripts_inserted += int(w_res.rowcount or 0)

        for sentence in word.sentences:
            sentence_id = deterministic_seed_uuid(sentence.logical_key)
            sentence_id_by_key[sentence.logical_key] = sentence_id
            sent_res = await session.execute(
                pg_insert(ExampleSentence)
                .values(
                    id=sentence_id,
                    word_id=word_id,
                    difficulty_level=sentence.difficulty_level,
                    sort_order=sentence.sort_order,
                    english_translation=sentence.english_translation,
                    is_published=False,
                )
                .on_conflict_do_nothing()
            )
            sentences_inserted += int(sent_res.rowcount or 0)

            for script, sent_script in sentence.scripts.items():
                ss_id = deterministic_seed_uuid(f"{sentence.logical_key}:script:{script.value}")
                ss_res = await session.execute(
                    pg_insert(ExampleSentenceScript)
                    .values(
                        id=ss_id,
                        sentence_id=sentence_id,
                        script=script,
                        sentence_text=sent_script.sentence_text,
                        pronunciation_note=sent_script.pronunciation_note,
                    )
                    .on_conflict_do_nothing()
                )
                sentence_scripts_inserted += int(ss_res.rowcount or 0)

    if dataset.lessons:
        for lesson in dataset.lessons:
            lesson_id = deterministic_seed_uuid(lesson.logical_key)
            l_res = await session.execute(
                pg_insert(Lesson)
                .values(
                    id=lesson_id,
                    category_id=category_id_by_slug[lesson.category_slug],
                    slug=lesson.slug,
                    difficulty_level=lesson.difficulty_level,
                    sort_order=lesson.sort_order,
                    estimated_minutes=lesson.estimated_minutes,
                    is_published=False,
                )
                .on_conflict_do_nothing()
            )
            lessons_inserted += int(l_res.rowcount or 0)

        lesson_slugs = [lesson.slug for lesson in dataset.lessons]
        lesson_slug_rows = (
            await session.execute(
                select(Lesson.slug, Lesson.id).where(Lesson.slug.in_(lesson_slugs))
            )
        ).all()
        lesson_id_by_slug: dict[str, UUID] = {row[0]: row[1] for row in lesson_slug_rows}

        for lesson in dataset.lessons:
            resolved_lesson_id = lesson_id_by_slug[lesson.slug]
            for script, lesson_script in lesson.scripts.items():
                ls_id = deterministic_seed_uuid(f"{lesson.logical_key}:script:{script.value}")
                ls_res = await session.execute(
                    pg_insert(LessonScript)
                    .values(
                        id=ls_id,
                        lesson_id=resolved_lesson_id,
                        script=script,
                        title=lesson_script.title,
                        summary=lesson_script.summary,
                        review_status=ReviewStatus.DRAFT,
                        is_published=False,
                        review_notes=lesson.review_notes,
                    )
                    .on_conflict_do_nothing()
                )
                lesson_scripts_inserted += int(ls_res.rowcount or 0)

            for step in lesson.steps:
                step_id = deterministic_seed_uuid(step.logical_key)
                letter_id = (
                    letter_id_by_key[step.target_key]
                    if step.step_type == LessonStepType.LETTER_INTRO
                    else None
                )
                word_id = (
                    word_id_by_key[step.target_key]
                    if step.step_type == LessonStepType.WORD_CARD
                    else None
                )
                sentence_id = (
                    sentence_id_by_key[step.target_key]
                    if step.step_type == LessonStepType.SENTENCE_PRACTICE
                    else None
                )
                step_res = await session.execute(
                    pg_insert(LessonStep)
                    .values(
                        id=step_id,
                        lesson_id=resolved_lesson_id,
                        step_order=step.step_order,
                        step_type=step.step_type,
                        letter_id=letter_id,
                        word_id=word_id,
                        sentence_id=sentence_id,
                    )
                    .on_conflict_do_nothing()
                )
                lesson_steps_inserted += int(step_res.rowcount or 0)

    return SeedResult(
        categories_inserted=categories_inserted,
        category_scripts_inserted=category_scripts_inserted,
        alphabets_inserted=alphabets_inserted,
        alphabet_scripts_inserted=alphabet_scripts_inserted,
        words_inserted=words_inserted,
        word_scripts_inserted=word_scripts_inserted,
        sentences_inserted=sentences_inserted,
        sentence_scripts_inserted=sentence_scripts_inserted,
        needs_review_items=count_items_needing_review(dataset),
        lessons_inserted=lessons_inserted,
        lesson_scripts_inserted=lesson_scripts_inserted,
        lesson_steps_inserted=lesson_steps_inserted,
    )
