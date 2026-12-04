from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.learning.lesson_models import Lesson, LessonScript, LessonStep, LessonStepType
from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    EditorialAuditLog,
    ExampleSentence,
    ExampleSentenceScript,
    LearningCategory,
    LearningCategoryScript,
    ReviewStatus,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.profiles.models import PunjabiScript

EntityType = Literal["category", "letter", "word", "sentence", "lesson"]


class PublishingError(RuntimeError):
    """Base error for editorial review and publishing operations."""


class InvalidReviewTransitionError(PublishingError):
    """Raised when a requested review_status transition is not permitted."""


class PublishValidationError(PublishingError):
    """Raised when a pre-publish dependency or completeness check fails."""


class UnpublishBlockedError(PublishingError):
    """Raised when unpublishing is blocked by published dependents or last-script rules."""


@dataclass(frozen=True)
class PlannedChange:
    """Single deterministic state change performed or previewed by publishing."""

    entity_type: str
    entity_id: UUID
    script: PunjabiScript | None
    field: str
    old_value: str | bool
    new_value: str | bool
    reason: str


_PARENT_MODELS: dict[EntityType, Any] = {
    "category": LearningCategory,
    "letter": AlphabetLetter,
    "word": VocabularyWord,
    "sentence": ExampleSentence,
    "lesson": Lesson,
}

_SCRIPT_MODELS: dict[EntityType, tuple[Any, Any]] = {
    "category": (LearningCategoryScript, LearningCategoryScript.category_id),
    "letter": (AlphabetLetterScript, AlphabetLetterScript.letter_id),
    "word": (VocabularyWordScript, VocabularyWordScript.word_id),
    "sentence": (ExampleSentenceScript, ExampleSentenceScript.sentence_id),
    "lesson": (LessonScript, LessonScript.lesson_id),
}

_ALLOWED_REVIEW_TRANSITIONS: dict[ReviewStatus, frozenset[ReviewStatus]] = {
    ReviewStatus.DRAFT: frozenset({ReviewStatus.IN_REVIEW}),
    ReviewStatus.IN_REVIEW: frozenset({ReviewStatus.APPROVED, ReviewStatus.DRAFT}),
    ReviewStatus.APPROVED: frozenset({ReviewStatus.DRAFT}),
}


def _require_transaction(session: AsyncSession) -> None:
    if not session.in_transaction():
        raise RuntimeError("Publishing operations must run inside an active transaction.")


def _require_non_empty_actor(actor: str | None, *, label: str = "Actor") -> str:
    if actor is None or not actor.strip():
        raise PublishValidationError(f"{label} identity must be non-empty.")
    return actor.strip()


def _record_change(
    session: AsyncSession,
    changes: list[PlannedChange],
    *,
    entity_type: str,
    entity_id: UUID,
    script: PunjabiScript | None,
    action: str,
    field: str,
    old_value: str | bool,
    new_value: str | bool,
    actor: str,
    reason: str,
    notes: str | None = None,
) -> None:
    changes.append(
        PlannedChange(
            entity_type=entity_type,
            entity_id=entity_id,
            script=script,
            field=field,
            old_value=old_value,
            new_value=new_value,
            reason=reason,
        )
    )
    session.add(
        EditorialAuditLog(
            entity_type=entity_type,
            entity_id=entity_id,
            script=script,
            action=action,
            field_name=field,
            old_value=str(old_value),
            new_value=str(new_value),
            actor=actor,
            notes=notes,
        )
    )


def _deduplicate_changes(changes: list[PlannedChange]) -> list[PlannedChange]:
    seen: set[tuple[str, UUID, PunjabiScript | None, str]] = set()
    unique: list[PlannedChange] = []
    for item in changes:
        key = (item.entity_type, item.entity_id, item.script, item.field)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


async def _get_parent(session: AsyncSession, entity_type: EntityType, entity_id: UUID) -> Any:
    model = _PARENT_MODELS[entity_type]
    row = (await session.execute(select(model).where(model.id == entity_id))).scalar_one_or_none()
    if row is None:
        raise PublishValidationError(f"{entity_type} {entity_id} not found.")
    return row


async def _get_script_row(
    session: AsyncSession,
    entity_type: EntityType,
    entity_id: UUID,
    script: PunjabiScript,
) -> Any:
    model, fk_col = _SCRIPT_MODELS[entity_type]
    row = (
        await session.execute(select(model).where(fk_col == entity_id, model.script == script))
    ).scalar_one_or_none()
    if row is None:
        raise PublishValidationError(
            f"{entity_type} {entity_id} has no translation for script '{script.value}'."
        )
    return row


async def _list_published_scripts(
    session: AsyncSession,
    entity_type: EntityType,
    entity_id: UUID,
) -> list[Any]:
    model, fk_col = _SCRIPT_MODELS[entity_type]
    return list(
        (
            await session.execute(
                select(model).where(
                    fk_col == entity_id,
                    model.is_published.is_(True),
                    model.review_status == ReviewStatus.APPROVED,
                )
            )
        )
        .scalars()
        .all()
    )


async def _validate_lesson_steps_for_script(
    session: AsyncSession,
    *,
    lesson_id: UUID,
    script: PunjabiScript,
    steps: list[LessonStep],
) -> None:
    if not steps:
        raise PublishValidationError(
            f"Lesson {lesson_id} must contain at least one lesson step before publishing."
        )

    for step in steps:
        if step.step_type == LessonStepType.LETTER_INTRO:
            assert step.letter_id is not None
            parent = await _get_parent(session, "letter", step.letter_id)
            if not parent.is_published:
                raise PublishValidationError(
                    f"Lesson {lesson_id} step {step.step_order} references unpublished "
                    f"letter {step.letter_id}."
                )
            target_script = await _get_script_row(session, "letter", step.letter_id, script)
            target_label = f"letter {step.letter_id}"
        elif step.step_type == LessonStepType.WORD_CARD:
            assert step.word_id is not None
            parent = await _get_parent(session, "word", step.word_id)
            if not parent.is_published:
                raise PublishValidationError(
                    f"Lesson {lesson_id} step {step.step_order} references unpublished "
                    f"word {step.word_id}."
                )
            target_script = await _get_script_row(session, "word", step.word_id, script)
            target_label = f"word {step.word_id}"
        else:
            assert step.sentence_id is not None
            parent = await _get_parent(session, "sentence", step.sentence_id)
            if not parent.is_published:
                raise PublishValidationError(
                    f"Lesson {lesson_id} step {step.step_order} references unpublished "
                    f"sentence {step.sentence_id}."
                )
            target_script = await _get_script_row(session, "sentence", step.sentence_id, script)
            target_label = f"sentence {step.sentence_id}"

        if target_script.review_status != ReviewStatus.APPROVED or not target_script.is_published:
            raise PublishValidationError(
                f"Lesson {lesson_id} script '{script.value}' requires approved and published "
                f"'{script.value}' translation for {target_label} (step {step.step_order})."
            )


async def _find_dependent_published_lesson_scripts(
    session: AsyncSession,
    *,
    entity_type: Literal["letter", "word", "sentence"],
    entity_id: UUID,
    script: PunjabiScript | None,
) -> list[tuple[Lesson, LessonScript]]:
    if entity_type == "letter":
        step_filter = LessonStep.letter_id == entity_id
    elif entity_type == "word":
        step_filter = LessonStep.word_id == entity_id
    else:
        step_filter = LessonStep.sentence_id == entity_id

    stmt = (
        select(Lesson, LessonScript)
        .join(LessonStep, LessonStep.lesson_id == Lesson.id)
        .join(LessonScript, LessonScript.lesson_id == Lesson.id)
        .where(step_filter, LessonScript.is_published.is_(True))
    )
    if script is not None:
        stmt = stmt.where(LessonScript.script == script)
    rows = (await session.execute(stmt)).all()
    return [(row[0], row[1]) for row in rows]


async def transition_script_review(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    script: PunjabiScript,
    to_status: ReviewStatus,
    reviewer: str,
    notes: str | None = None,
    force: bool = False,
    cascade_dependents: bool = False,
) -> list[PlannedChange]:
    """Transition a script row's review_status and persist structured reviewer audit data."""
    _require_transaction(session)
    reviewer_clean = _require_non_empty_actor(reviewer, label="Reviewer")

    script_row = await _get_script_row(session, entity_type, entity_id, script)
    current = script_row.review_status
    if to_status not in _ALLOWED_REVIEW_TRANSITIONS[current]:
        raise InvalidReviewTransitionError(
            f"Transition '{current.value}' -> '{to_status.value}' is not allowed on "
            f"{entity_type}_scripts ({entity_id}, {script.value})."
        )

    changes: list[PlannedChange] = []
    if (
        current == ReviewStatus.APPROVED
        and to_status == ReviewStatus.DRAFT
        and script_row.is_published
    ):
        changes.extend(
            await unpublish_script(
                session,
                entity_type=entity_type,
                entity_id=entity_id,
                script=script,
                force=force,
                cascade_dependents=cascade_dependents,
                actor=reviewer_clean,
            )
        )

    reviewed_at = datetime.now(UTC)
    script_row.reviewed_by = reviewer_clean
    script_row.reviewed_at = reviewed_at
    if notes is not None and notes.strip():
        entry = f"[{reviewed_at.isoformat()}] {reviewer_clean}: {notes.strip()}"
        script_row.review_notes = (
            f"{script_row.review_notes}\n{entry}" if script_row.review_notes else entry
        )

    script_row.review_status = to_status
    _record_change(
        session,
        changes,
        entity_type=f"{entity_type}_script",
        entity_id=entity_id,
        script=script,
        action="review_transition",
        field="review_status",
        old_value=current.value,
        new_value=to_status.value,
        actor=reviewer_clean,
        reason=f"Review transition by {reviewer_clean}",
        notes=notes.strip() if notes and notes.strip() else None,
    )
    await session.flush()
    return _deduplicate_changes(changes)


async def publish_script(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    script: PunjabiScript,
    actor: str,
) -> list[PlannedChange]:
    """Publish an approved script translation after checking compatibility rules."""
    _require_transaction(session)
    actor_clean = _require_non_empty_actor(actor)
    script_row = await _get_script_row(session, entity_type, entity_id, script)
    if script_row.review_status != ReviewStatus.APPROVED:
        raise PublishValidationError(
            f"Cannot publish {entity_type}_script ({entity_id}, {script.value}): "
            f"review_status is '{script_row.review_status.value}', expected 'approved'."
        )
    if not script_row.reviewed_by or not script_row.reviewed_by.strip():
        raise PublishValidationError(
            f"Cannot publish {entity_type}_script ({entity_id}, {script.value}): "
            "approved script is missing reviewer identity."
        )

    if entity_type == "word" and script_row.starting_letter_id is not None:
        letter = await _get_parent(session, "letter", script_row.starting_letter_id)
        if not letter.is_published:
            raise PublishValidationError(
                f"Word {entity_id} ({script.value}) references unpublished "
                f"starting_letter_id {script_row.starting_letter_id}."
            )
        letter_script = await _get_script_row(
            session, "letter", script_row.starting_letter_id, script
        )
        if letter_script.review_status != ReviewStatus.APPROVED or not letter_script.is_published:
            raise PublishValidationError(
                f"Word {entity_id} ({script.value}) starting_letter_id "
                f"{script_row.starting_letter_id} is not approved and published "
                f"in '{script.value}'."
            )

    if entity_type == "lesson":
        steps = list(
            (
                await session.execute(
                    select(LessonStep)
                    .where(LessonStep.lesson_id == entity_id)
                    .order_by(LessonStep.step_order.asc())
                )
            )
            .scalars()
            .all()
        )
        await _validate_lesson_steps_for_script(
            session, lesson_id=entity_id, script=script, steps=steps
        )

    if script_row.is_published:
        return []

    script_row.is_published = True
    changes: list[PlannedChange] = []
    _record_change(
        session,
        changes,
        entity_type=f"{entity_type}_script",
        entity_id=entity_id,
        script=script,
        action="publish_script",
        field="is_published",
        old_value=False,
        new_value=True,
        actor=actor_clean,
        reason="Publish approved script translation",
    )
    await session.flush()
    return changes


async def publish_parent(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    actor: str,
) -> list[PlannedChange]:
    """Publish a parent entity after validating category, scripts, and step dependencies."""
    _require_transaction(session)
    actor_clean = _require_non_empty_actor(actor)
    parent = await _get_parent(session, entity_type, entity_id)
    published_scripts = await _list_published_scripts(session, entity_type, entity_id)

    if entity_type == "category":
        if not published_scripts:
            raise PublishValidationError(
                f"Category {entity_id} requires at least one approved and published script."
            )
    elif entity_type == "letter":
        category = await _get_parent(session, "category", parent.category_id)
        if not category.is_published:
            raise PublishValidationError(
                f"Letter {entity_id} cannot be published while category {parent.category_id} "
                "is unpublished."
            )
        native_published = [
            s
            for s in published_scripts
            if s.script in {PunjabiScript.SHAHMUKHI, PunjabiScript.GURMUKHI}
        ]
        if not native_published:
            raise PublishValidationError(
                f"Letter {entity_id} requires at least one approved and published native script "
                "(shahmukhi or gurmukhi)."
            )
    elif entity_type == "word":
        category = await _get_parent(session, "category", parent.category_id)
        if not category.is_published:
            raise PublishValidationError(
                f"Word {entity_id} cannot be published while category {parent.category_id} "
                "is unpublished."
            )
        if not published_scripts:
            raise PublishValidationError(
                f"Word {entity_id} requires at least one approved and published script."
            )
        for ws in published_scripts:
            if ws.starting_letter_id is not None:
                letter = await _get_parent(session, "letter", ws.starting_letter_id)
                if not letter.is_published:
                    raise PublishValidationError(
                        f"Word {entity_id} ({ws.script.value}) references unpublished "
                        f"starting_letter_id {ws.starting_letter_id}."
                    )
    elif entity_type == "sentence":
        word = await _get_parent(session, "word", parent.word_id)
        if not word.is_published:
            raise PublishValidationError(
                f"Sentence {entity_id} cannot be published while word {parent.word_id} "
                "is unpublished."
            )
        if not published_scripts:
            raise PublishValidationError(
                f"Sentence {entity_id} requires at least one approved and published script."
            )
    elif entity_type == "lesson":
        category = await _get_parent(session, "category", parent.category_id)
        if not category.is_published:
            raise PublishValidationError(
                f"Lesson {entity_id} cannot be published while category {parent.category_id} "
                "is unpublished."
            )
        if not published_scripts:
            raise PublishValidationError(
                f"Lesson {entity_id} requires at least one approved and published lesson script."
            )
        steps = list(
            (
                await session.execute(
                    select(LessonStep)
                    .where(LessonStep.lesson_id == entity_id)
                    .order_by(LessonStep.step_order.asc())
                )
            )
            .scalars()
            .all()
        )
        for ls in published_scripts:
            await _validate_lesson_steps_for_script(
                session, lesson_id=entity_id, script=ls.script, steps=steps
            )

    if parent.is_published:
        return []

    parent.is_published = True
    changes: list[PlannedChange] = []
    _record_change(
        session,
        changes,
        entity_type=entity_type,
        entity_id=entity_id,
        script=None,
        action="publish_parent",
        field="is_published",
        old_value=False,
        new_value=True,
        actor=actor_clean,
        reason=f"Publish {entity_type}",
    )
    await session.flush()
    return changes


async def unpublish_script(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    script: PunjabiScript,
    actor: str,
    force: bool = False,
    cascade_dependents: bool = False,
    _visited_scripts: set[tuple[EntityType, UUID, PunjabiScript]] | None = None,
    _visited_parents: set[tuple[EntityType, UUID]] | None = None,
) -> list[PlannedChange]:
    """Unpublish a script translation while enforcing dependency and last-script safety."""
    _require_transaction(session)
    actor_clean = _require_non_empty_actor(actor)
    visited_scripts = _visited_scripts if _visited_scripts is not None else set()
    visited_parents = _visited_parents if _visited_parents is not None else set()
    script_key = (entity_type, entity_id, script)
    if script_key in visited_scripts:
        return []
    visited_scripts.add(script_key)

    parent = await _get_parent(session, entity_type, entity_id)
    script_row = await _get_script_row(session, entity_type, entity_id, script)
    if not script_row.is_published:
        return []

    changes: list[PlannedChange] = []
    blockers: list[str] = []

    if entity_type in {"letter", "word", "sentence"}:
        dep_lesson_scripts = await _find_dependent_published_lesson_scripts(
            session,
            entity_type=entity_type,  # type: ignore[arg-type]
            entity_id=entity_id,
            script=script,
        )
        if dep_lesson_scripts:
            if not cascade_dependents:
                for lesson, ls in dep_lesson_scripts:
                    blockers.append(f"lesson_script({lesson.id}, {ls.script.value})")
            else:
                for lesson, ls in dep_lesson_scripts:
                    changes.extend(
                        await unpublish_script(
                            session,
                            entity_type="lesson",
                            entity_id=lesson.id,
                            script=ls.script,
                            force=False,
                            cascade_dependents=True,
                            actor=actor_clean,
                            _visited_scripts=visited_scripts,
                            _visited_parents=visited_parents,
                        )
                    )

    if entity_type == "letter":
        dep_word_scripts = (
            await session.execute(
                select(VocabularyWord, VocabularyWordScript)
                .join(VocabularyWordScript, VocabularyWordScript.word_id == VocabularyWord.id)
                .where(
                    VocabularyWordScript.starting_letter_id == entity_id,
                    VocabularyWordScript.script == script,
                    VocabularyWordScript.is_published.is_(True),
                )
            )
        ).all()
        if dep_word_scripts and not cascade_dependents:
            for word, ws in dep_word_scripts:
                blockers.append(f"word_script({word.id}, {ws.script.value})")
        elif dep_word_scripts and cascade_dependents:
            for word, ws in dep_word_scripts:
                changes.extend(
                    await unpublish_script(
                        session,
                        entity_type="word",
                        entity_id=word.id,
                        script=ws.script,
                        force=False,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_scripts=visited_scripts,
                        _visited_parents=visited_parents,
                    )
                )

    if blockers:
        raise UnpublishBlockedError(
            f"Cannot unpublish {entity_type}_script ({entity_id}, {script.value}); "
            f"blocked by published dependents: {', '.join(sorted(set(blockers)))}"
        )

    other_published = [
        s
        for s in await _list_published_scripts(session, entity_type, entity_id)
        if s.script != script
    ]
    if parent.is_published and not other_published:
        if cascade_dependents and not force:
            changes.extend(
                await unpublish_parent(
                    session,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    cascade_dependents=True,
                    actor=actor_clean,
                    _visited_parents=visited_parents,
                )
            )
        elif not force:
            raise UnpublishBlockedError(
                f"Cannot unpublish last published script ({script.value}) on published "
                f"{entity_type} {entity_id} without --force."
            )

    if script_row.is_published:
        script_row.is_published = False
        _record_change(
            session,
            changes,
            entity_type=f"{entity_type}_script",
            entity_id=entity_id,
            script=script,
            action="unpublish_script",
            field="is_published",
            old_value=True,
            new_value=False,
            actor=actor_clean,
            reason="Unpublish script translation",
        )
        await session.flush()

    return _deduplicate_changes(changes)


async def unpublish_parent(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    actor: str,
    cascade_dependents: bool = False,
    _visited_parents: set[tuple[EntityType, UUID]] | None = None,
) -> list[PlannedChange]:
    """Unpublish a parent entity, refusing if published dependents exist unless cascading."""
    _require_transaction(session)
    actor_clean = _require_non_empty_actor(actor)
    visited = _visited_parents if _visited_parents is not None else set()
    parent_key = (entity_type, entity_id)
    if parent_key in visited:
        return []
    visited.add(parent_key)

    parent = await _get_parent(session, entity_type, entity_id)
    if not parent.is_published:
        return []

    changes: list[PlannedChange] = []
    blockers: list[str] = []

    if entity_type == "category":
        lessons = list(
            (
                await session.execute(
                    select(Lesson).where(
                        Lesson.category_id == entity_id,
                        Lesson.is_published.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        words = list(
            (
                await session.execute(
                    select(VocabularyWord).where(
                        VocabularyWord.category_id == entity_id,
                        VocabularyWord.is_published.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        letters = list(
            (
                await session.execute(
                    select(AlphabetLetter).where(
                        AlphabetLetter.category_id == entity_id,
                        AlphabetLetter.is_published.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        if not cascade_dependents:
            blockers.extend(f"lesson({item.id})" for item in lessons)
            blockers.extend(f"word({item.id})" for item in words)
            blockers.extend(f"letter({item.id})" for item in letters)
        else:
            for item in lessons:
                changes.extend(
                    await unpublish_parent(
                        session,
                        entity_type="lesson",
                        entity_id=item.id,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_parents=visited,
                    )
                )
            for item in words:
                changes.extend(
                    await unpublish_parent(
                        session,
                        entity_type="word",
                        entity_id=item.id,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_parents=visited,
                    )
                )
            for item in letters:
                changes.extend(
                    await unpublish_parent(
                        session,
                        entity_type="letter",
                        entity_id=item.id,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_parents=visited,
                    )
                )

    elif entity_type == "letter":
        dep_lessons = list(
            (
                await session.execute(
                    select(Lesson)
                    .join(LessonStep, LessonStep.lesson_id == Lesson.id)
                    .where(LessonStep.letter_id == entity_id, Lesson.is_published.is_(True))
                )
            )
            .scalars()
            .all()
        )
        dep_words = list(
            (
                await session.execute(
                    select(VocabularyWord)
                    .join(VocabularyWordScript, VocabularyWordScript.word_id == VocabularyWord.id)
                    .where(
                        VocabularyWordScript.starting_letter_id == entity_id,
                        VocabularyWord.is_published.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        if not cascade_dependents:
            blockers.extend(f"lesson({item.id})" for item in dep_lessons)
            blockers.extend(f"word({item.id})" for item in dep_words)
        else:
            for item in dep_lessons:
                changes.extend(
                    await unpublish_parent(
                        session,
                        entity_type="lesson",
                        entity_id=item.id,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_parents=visited,
                    )
                )
            for item in dep_words:
                changes.extend(
                    await unpublish_parent(
                        session,
                        entity_type="word",
                        entity_id=item.id,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_parents=visited,
                    )
                )

    elif entity_type == "word":
        dep_sentences = list(
            (
                await session.execute(
                    select(ExampleSentence).where(
                        ExampleSentence.word_id == entity_id,
                        ExampleSentence.is_published.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        dep_lessons = list(
            (
                await session.execute(
                    select(Lesson)
                    .join(LessonStep, LessonStep.lesson_id == Lesson.id)
                    .where(LessonStep.word_id == entity_id, Lesson.is_published.is_(True))
                )
            )
            .scalars()
            .all()
        )
        if not cascade_dependents:
            blockers.extend(f"sentence({item.id})" for item in dep_sentences)
            blockers.extend(f"lesson({item.id})" for item in dep_lessons)
        else:
            for item in dep_lessons:
                changes.extend(
                    await unpublish_parent(
                        session,
                        entity_type="lesson",
                        entity_id=item.id,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_parents=visited,
                    )
                )
            for item in dep_sentences:
                changes.extend(
                    await unpublish_parent(
                        session,
                        entity_type="sentence",
                        entity_id=item.id,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_parents=visited,
                    )
                )

    elif entity_type == "sentence":
        dep_lessons = list(
            (
                await session.execute(
                    select(Lesson)
                    .join(LessonStep, LessonStep.lesson_id == Lesson.id)
                    .where(LessonStep.sentence_id == entity_id, Lesson.is_published.is_(True))
                )
            )
            .scalars()
            .all()
        )
        if not cascade_dependents:
            blockers.extend(f"lesson({item.id})" for item in dep_lessons)
        else:
            for item in dep_lessons:
                changes.extend(
                    await unpublish_parent(
                        session,
                        entity_type="lesson",
                        entity_id=item.id,
                        cascade_dependents=True,
                        actor=actor_clean,
                        _visited_parents=visited,
                    )
                )

    if blockers:
        raise UnpublishBlockedError(
            f"Cannot unpublish {entity_type} {entity_id}; blocked by published dependents: "
            f"{', '.join(sorted(set(blockers)))}"
        )

    parent.is_published = False
    _record_change(
        session,
        changes,
        entity_type=entity_type,
        entity_id=entity_id,
        script=None,
        action="unpublish_parent",
        field="is_published",
        old_value=True,
        new_value=False,
        actor=actor_clean,
        reason=f"Unpublish {entity_type}",
    )
    await session.flush()
    return _deduplicate_changes(changes)
