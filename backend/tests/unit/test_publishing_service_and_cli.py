from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from app.core.config import Settings
from app.modules.learning.lesson_models import Lesson, LessonScript, LessonStep, LessonStepType
from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    DifficultyLevel,
    EditorialAuditLog,
    ExampleSentence,
    LearningCategory,
    LearningCategoryScript,
    ReviewStatus,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.learning.publishing.cli import build_parser, main
from app.modules.learning.publishing.credentials import (
    _EXPECTED_RLS_POLICIES,
    _FORBIDDEN_UPDATE_COLUMNS,
    _PARENT_TABLES,
    _PARENT_UPDATE_COLUMNS,
    _PROTECTED_TABLE_NAMES,
    _SCRIPT_TABLES,
    _SCRIPT_UPDATE_COLUMNS,
    PublishCredentialError,
    create_publish_engine,
    validate_publisher_role,
)
from app.modules.learning.publishing.service import (
    InvalidReviewTransitionError,
    PublishValidationError,
    UnpublishBlockedError,
    publish_parent,
    publish_script,
    transition_script_review,
    unpublish_parent,
    unpublish_script,
)
from app.modules.profiles.models import PunjabiScript
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

CAT_ID = UUID("550e8400-e29b-41d4-a716-446655440101")
LETTER_ID = UUID("550e8400-e29b-41d4-a716-446655440201")
WORD_ID = UUID("550e8400-e29b-41d4-a716-446655440301")
SENT_ID = UUID("550e8400-e29b-41d4-a716-446655440401")
LESSON_ID = UUID("550e8400-e29b-41d4-a716-446655440501")

_N_TBL = len(_PROTECTED_TABLE_NAMES)
_N_ACOL = (
    len(_PARENT_TABLES) * len(_PARENT_UPDATE_COLUMNS)
    + len(_SCRIPT_TABLES) * len(_SCRIPT_UPDATE_COLUMNS)
)
_N_FCOL = len(_FORBIDDEN_UPDATE_COLUMNS)


def _valid_role_row(
    role_name: str = "lokvirsa_publisher",
    *,
    rolsuper: bool = False,
    rolbypassrls: bool = False,
    rolcreaterole: bool = False,
    rolcreatedb: bool = False,
    has_unsafe_membership: bool = False,
    owns_protected_table: bool = False,
    can_insert_audit: bool = True,
    can_update_steps: bool = False,
    missing_select_idx: int | None = None,
    missing_acol_idx: int | None = None,
    excess_fcol_idx: int | None = None,
    excess_del_idx: int | None = None,
) -> tuple[object, ...]:
    sels = [i != missing_select_idx for i in range(_N_TBL)]
    acols = [i != missing_acol_idx for i in range(_N_ACOL)]
    fcols = [i == excess_fcol_idx for i in range(_N_FCOL)]
    dels = [i == excess_del_idx for i in range(_N_TBL)]
    return (
        role_name,
        rolsuper,
        rolbypassrls,
        rolcreaterole,
        rolcreatedb,
        has_unsafe_membership,
        owns_protected_table,
        can_insert_audit,
        can_update_steps,
        *sels,
        *acols,
        *fcols,
        *dels,
    )


def _valid_policy_rows(role_name: str = "lokvirsa_publisher") -> list[tuple[object, ...]]:
    rows: list[tuple[object, ...]] = []
    for (tbl, pname), cmd in _EXPECTED_RLS_POLICIES.items():
        qual = "true" if cmd in {"SELECT", "UPDATE"} else None
        with_check = "true" if cmd in {"UPDATE", "INSERT"} else None
        rows.append((tbl, pname, cmd, "PERMISSIVE", [role_name], qual, with_check))
    return rows


def _scalar_res(val: object) -> MagicMock:
    res = MagicMock()
    res.scalar_one_or_none.return_value = val
    res.scalars.return_value.all.return_value = val if isinstance(val, list) else []
    res.all.return_value = val if isinstance(val, list) else []
    return res


def test_create_publish_engine_never_falls_back_to_runtime_database_url() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://app_user:secret@localhost:5432/lokvirsa",
        publish_database_url=None,
    )
    with pytest.raises(PublishCredentialError, match="PUBLISH_DATABASE_URL"):
        create_publish_engine(settings)

    pub_settings = Settings(
        database_url="postgresql+asyncpg://app_user:secret@localhost:5432/lokvirsa",
        publish_database_url=(
            "postgresql+asyncpg://lokvirsa_publisher:pubsecret@localhost:5432/lokvirsa"
        ),
    )
    engine = create_publish_engine(pub_settings)
    assert engine.url.username == "lokvirsa_publisher"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("role_row", "expected_msg"),
    [
        (_valid_role_row("anon", has_unsafe_membership=True), "disallowed role membership"),
        (
            _valid_role_row("authenticated", has_unsafe_membership=True),
            "disallowed role membership",
        ),
        (
            _valid_role_row("custom_auth_member", has_unsafe_membership=True),
            "disallowed role membership",
        ),
        (_valid_role_row("postgres", rolsuper=True), "excessive privileges"),
        (_valid_role_row("bypass_role", rolbypassrls=True), "excessive privileges"),
        (_valid_role_row("role_creator", rolcreaterole=True), "excessive privileges"),
        (_valid_role_row("db_creator", rolcreatedb=True), "excessive privileges"),
        (_valid_role_row("table_owner", owns_protected_table=True), "owns protected content"),
        (_valid_role_row("no_audit", can_insert_audit=False), "audit-insert"),
        (_valid_role_row("step_writer", can_update_steps=True), "lesson_steps"),
        (_valid_role_row("missing_sel", missing_select_idx=0), "lacks required SELECT"),
        (_valid_role_row("missing_col", missing_acol_idx=0), "workflow UPDATE"),
        (_valid_role_row("content_editor", excess_fcol_idx=1), "excessive content UPDATE"),
        (_valid_role_row("deleter", excess_del_idx=0), "DELETE privileges"),
    ],
)
async def test_validate_publisher_role_rejects_public_or_unprivileged_roles(
    role_row: tuple[object, ...],
    expected_msg: str,
) -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True
    role_res = MagicMock()
    role_res.one_or_none.return_value = role_row
    policy_res = MagicMock()
    policy_res.all.return_value = _valid_policy_rows()
    session.execute.side_effect = [role_res, policy_res]

    with pytest.raises(PublishCredentialError, match=expected_msg):
        await validate_publisher_role(session)


@pytest.mark.anyio
async def test_validate_publisher_role_rejects_weakened_unexpected_or_missing_policies() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    def _run_with_policies(policies: list[tuple[object, ...]]) -> None:
        role_res = MagicMock()
        role_res.one_or_none.return_value = _valid_role_row()
        policy_res = MagicMock()
        policy_res.all.return_value = policies
        session.execute.side_effect = [role_res, policy_res]

    # Missing a policy
    _run_with_policies(_valid_policy_rows()[:-1])
    with pytest.raises(PublishCredentialError, match="missing required RLS policies"):
        await validate_publisher_role(session)

    # Unexpected extra FOR ALL policy
    extra = [
        *_valid_policy_rows(),
        ("lessons", "lessons_all", "ALL", "PERMISSIVE", ["lokvirsa_publisher"], "true", "true"),
    ]
    _run_with_policies(extra)
    with pytest.raises(PublishCredentialError, match="Unexpected or mismatched RLS policy"):
        await validate_publisher_role(session)

    # Altered USING expression (e.g. false)
    weakened = _valid_policy_rows()
    tbl, pname, cmd, perm, roles, _qual, wc = weakened[0]
    weakened[0] = (tbl, pname, cmd, perm, roles, "false", wc)
    _run_with_policies(weakened)
    with pytest.raises(PublishCredentialError, match="unexpected expression"):
        await validate_publisher_role(session)

    # Policy targeting multiple roles
    multi_role = _valid_policy_rows()
    tbl, pname, cmd, perm, _roles, qual, wc = multi_role[0]
    multi_role[0] = (tbl, pname, cmd, perm, ["lokvirsa_publisher", "anon"], qual, wc)
    _run_with_policies(multi_role)
    with pytest.raises(PublishCredentialError, match="must target only"):
        await validate_publisher_role(session)


@pytest.mark.anyio
async def test_validate_publisher_role_fails_closed_when_role_metadata_missing() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True
    res = MagicMock()
    res.one_or_none.return_value = None
    session.execute.return_value = res

    with pytest.raises(PublishCredentialError, match="Unable to verify database role metadata"):
        await validate_publisher_role(session)


@pytest.mark.anyio
async def test_validate_publisher_role_accepts_editorial_role() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True
    role_res = MagicMock()
    role_res.one_or_none.return_value = _valid_role_row()
    policy_res = MagicMock()
    policy_res.all.return_value = _valid_policy_rows()
    session.execute.side_effect = [role_res, policy_res]

    role = await validate_publisher_role(session)
    assert role == "lokvirsa_publisher"


@pytest.mark.anyio
async def test_review_transitions_persist_reviewer_timestamp_notes_and_audit_log() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    row = LessonScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440511"),
        lesson_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
        title="الف سبق",
        review_status=ReviewStatus.DRAFT,
        is_published=False,
        review_notes="Initial seed note",
    )
    lesson = Lesson(
        id=LESSON_ID,
        category_id=CAT_ID,
        slug="alif",
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        estimated_minutes=5,
        is_published=False,
    )

    with pytest.raises(PublishValidationError, match="Reviewer identity"):
        await transition_script_review(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=PunjabiScript.SHAHMUKHI,
            to_status=ReviewStatus.IN_REVIEW,
            reviewer="   ",
        )

    session.execute.return_value = _scalar_res(row)
    with pytest.raises(InvalidReviewTransitionError, match="draft' -> 'approved"):
        await transition_script_review(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=PunjabiScript.SHAHMUKHI,
            to_status=ReviewStatus.APPROVED,
            reviewer="linguist-1",
        )

    session.execute.return_value = _scalar_res(row)
    await transition_script_review(
        session,
        entity_type="lesson",
        entity_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
        to_status=ReviewStatus.IN_REVIEW,
        reviewer="linguist-1",
    )
    assert row.review_status == ReviewStatus.IN_REVIEW
    assert row.reviewed_by == "linguist-1"
    assert row.reviewed_at is not None

    await transition_script_review(
        session,
        entity_type="lesson",
        entity_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
        to_status=ReviewStatus.APPROVED,
        reviewer="linguist-2",
        notes="Checked Unicode NFC",
    )
    assert row.review_status == ReviewStatus.APPROVED
    assert row.reviewed_by == "linguist-2"
    assert "Initial seed note" in (row.review_notes or "")
    assert "Checked Unicode NFC" in (row.review_notes or "")
    assert any(
        isinstance(call.args[0], EditorialAuditLog) for call in session.add.call_args_list
    )

    row.is_published = True
    session.execute.side_effect = [
        _scalar_res(row),
        _scalar_res(lesson),
        _scalar_res(row),
        _scalar_res([]),
    ]
    changes = await transition_script_review(
        session,
        entity_type="lesson",
        entity_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
        to_status=ReviewStatus.DRAFT,
        reviewer="linguist-2",
    )
    assert row.review_status == ReviewStatus.DRAFT
    assert row.is_published is False
    assert any(c.field == "is_published" and c.new_value is False for c in changes)


@pytest.mark.anyio
async def test_publish_script_requires_approved_reviewer_and_same_script_targets() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    draft_cat_script = LearningCategoryScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440111"),
        category_id=CAT_ID,
        script=PunjabiScript.SHAHMUKHI,
        title="الف",
        review_status=ReviewStatus.IN_REVIEW,
        is_published=False,
    )
    session.execute.return_value = _scalar_res(draft_cat_script)
    with pytest.raises(PublishValidationError, match="expected 'approved'"):
        await publish_script(
            session,
            entity_type="category",
            entity_id=CAT_ID,
            script=PunjabiScript.SHAHMUKHI,
            actor="operator-1",
        )

    lesson_script = LessonScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440511"),
        lesson_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
        title="الف سبق",
        review_status=ReviewStatus.APPROVED,
        reviewed_by="linguist-1",
        is_published=False,
    )
    step = LessonStep(
        id=UUID("550e8400-e29b-41d4-a716-446655440521"),
        lesson_id=LESSON_ID,
        step_order=1,
        step_type=LessonStepType.WORD_CARD,
        word_id=WORD_ID,
    )
    pub_word = VocabularyWord(
        id=WORD_ID,
        category_id=CAT_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        english_meaning="Water",
        is_published=True,
    )
    unpub_word_script = VocabularyWordScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440311"),
        word_id=WORD_ID,
        script=PunjabiScript.SHAHMUKHI,
        word_text="پانی",
        review_status=ReviewStatus.APPROVED,
        reviewed_by="linguist-1",
        is_published=False,
    )
    session.execute.side_effect = [
        _scalar_res(lesson_script),
        _scalar_res([step]),
        _scalar_res(pub_word),
        _scalar_res(unpub_word_script),
    ]
    with pytest.raises(PublishValidationError, match="approved and published 'shahmukhi'"):
        await publish_script(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=PunjabiScript.SHAHMUKHI,
            actor="operator-1",
        )

    unpub_word_script.is_published = True
    session.execute.side_effect = [
        _scalar_res(lesson_script),
        _scalar_res([step]),
        _scalar_res(pub_word),
        _scalar_res(unpub_word_script),
    ]
    changes = await publish_script(
        session,
        entity_type="lesson",
        entity_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
        actor="  operator-1  ",
    )
    assert lesson_script.is_published is True
    assert len(changes) == 1 and changes[0].new_value is True
    audit_logs = [
        call.args[0]
        for call in session.add.call_args_list
        if isinstance(call.args[0], EditorialAuditLog)
    ]
    assert audit_logs[-1].actor == "operator-1"


@pytest.mark.anyio
async def test_publish_parent_checks_category_and_native_letter_script() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    draft_cat = LearningCategory(
        id=CAT_ID,
        slug="alpha",
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        is_published=False,
    )
    letter = AlphabetLetter(
        id=LETTER_ID,
        category_id=CAT_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        is_published=False,
    )
    letter_script = AlphabetLetterScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440211"),
        letter_id=LETTER_ID,
        script=PunjabiScript.GURMUKHI,
        character="ੳ",
        letter_name="Ura",
        letter_order=1,
        review_status=ReviewStatus.APPROVED,
        is_published=True,
    )

    session.execute.side_effect = [
        _scalar_res(letter),
        _scalar_res([letter_script]),
        _scalar_res(draft_cat),
    ]
    with pytest.raises(PublishValidationError, match="category .* is unpublished"):
        await publish_parent(
            session,
            entity_type="letter",
            entity_id=LETTER_ID,
            actor="operator-1",
        )


@pytest.mark.anyio
async def test_letter_script_cascade_unpublishes_parent_word_when_last_script_removed() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    pub_letter = AlphabetLetter(
        id=LETTER_ID,
        category_id=CAT_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        is_published=True,
    )
    pub_letter_script = AlphabetLetterScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440211"),
        letter_id=LETTER_ID,
        script=PunjabiScript.SHAHMUKHI,
        character="ا",
        letter_name="Alif",
        letter_order=1,
        review_status=ReviewStatus.APPROVED,
        is_published=True,
    )
    pub_word = VocabularyWord(
        id=WORD_ID,
        category_id=CAT_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        english_meaning="Water",
        is_published=True,
    )
    pub_word_script = VocabularyWordScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440311"),
        word_id=WORD_ID,
        script=PunjabiScript.SHAHMUKHI,
        word_text="پانی",
        starting_letter_id=LETTER_ID,
        review_status=ReviewStatus.APPROVED,
        is_published=True,
    )

    # Cascade from letter_script -> word_script -> word (because word loses its last script).
    session.execute.side_effect = [
        _scalar_res(pub_letter),
        _scalar_res(pub_letter_script),
        _scalar_res([]),                        # dep_lesson_scripts for letter
        _scalar_res([(pub_word, pub_word_script)]),  # dep_word_scripts for letter
        _scalar_res(pub_word),                  # unpublish_script(word) -> _get_parent
        _scalar_res(pub_word_script),           # unpublish_script(word) -> _get_script_row
        _scalar_res([]),                        # dep_lesson_scripts for word
        _scalar_res([pub_word_script]),         # other_published for word (empty after filter)
        _scalar_res(pub_word),                  # unpublish_parent(word) -> _get_parent
        _scalar_res([]),                        # dep_sentences for word
        _scalar_res([]),                        # dep_lessons for word
        _scalar_res([pub_letter_script]),       # other_published for letter
        _scalar_res(pub_letter),                # unpublish_parent(letter) -> _get_parent
        _scalar_res([]),                        # dep_lessons for letter
        _scalar_res([]),                        # dep_words for letter (word already unpublished)
    ]

    changes = await unpublish_script(
        session,
        entity_type="letter",
        entity_id=LETTER_ID,
        script=PunjabiScript.SHAHMUKHI,
        actor="operator-1",
        force=False,
        cascade_dependents=True,
    )
    assert pub_word.is_published is False
    assert pub_word_script.is_published is False
    assert pub_letter.is_published is False
    assert pub_letter_script.is_published is False
    assert session.flush.await_count >= 4
    assert len(changes) == 4


@pytest.mark.anyio
async def test_diamond_dependency_cascade_processes_each_entity_once_with_flush() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    pub_cat = LearningCategory(
        id=CAT_ID,
        slug="alpha",
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        is_published=True,
    )
    pub_word = VocabularyWord(
        id=WORD_ID,
        category_id=CAT_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        english_meaning="Water",
        is_published=True,
    )
    pub_lesson = Lesson(
        id=LESSON_ID,
        category_id=CAT_ID,
        slug="water-lesson",
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        estimated_minutes=5,
        is_published=True,
    )

    # Diamond: Category -> Lesson AND Category -> Word -> Lesson.
    # Because Lesson is flushed after first unpublish, it is visited once and never duplicated.
    async def _fake_execute(stmt: object) -> MagicMock:
        sql = str(stmt)
        if "FROM public.learning_categories" in sql:
            return _scalar_res(pub_cat)
        if "FROM public.lessons" in sql:
            if "WHERE" in sql and "is_published IS true" in sql:
                return _scalar_res([pub_lesson] if pub_lesson.is_published else [])
            return _scalar_res(pub_lesson)
        if "FROM public.vocabulary_words" in sql:
            if "WHERE" in sql and "is_published IS true" in sql:
                return _scalar_res([pub_word] if pub_word.is_published else [])
            return _scalar_res(pub_word)
        return _scalar_res([])

    session.execute.side_effect = _fake_execute

    changes = await unpublish_parent(
        session,
        entity_type="category",
        entity_id=CAT_ID,
        actor="operator-1",
        cascade_dependents=True,
    )
    lesson_changes = [c for c in changes if c.entity_type == "lesson"]
    assert len(lesson_changes) == 1
    assert pub_lesson.is_published is False
    assert pub_word.is_published is False
    assert pub_cat.is_published is False


@pytest.mark.anyio
async def test_unpublish_blocks_dependents_and_force_never_bypasses_dependents() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    pub_word = VocabularyWord(
        id=WORD_ID,
        category_id=CAT_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        english_meaning="Water",
        is_published=True,
    )
    pub_word_script = VocabularyWordScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440311"),
        word_id=WORD_ID,
        script=PunjabiScript.SHAHMUKHI,
        word_text="پانی",
        review_status=ReviewStatus.APPROVED,
        is_published=True,
    )
    pub_lesson = Lesson(
        id=LESSON_ID,
        category_id=CAT_ID,
        slug="water-lesson",
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        estimated_minutes=5,
        is_published=True,
    )
    pub_lesson_script = LessonScript(
        id=UUID("550e8400-e29b-41d4-a716-446655440511"),
        lesson_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
        title="پانی سبق",
        review_status=ReviewStatus.APPROVED,
        is_published=True,
    )

    session.execute.side_effect = [
        _scalar_res(pub_word),
        _scalar_res(pub_word_script),
        _scalar_res([(pub_lesson, pub_lesson_script)]),
    ]
    with pytest.raises(UnpublishBlockedError, match="blocked by published dependents"):
        await unpublish_script(
            session,
            entity_type="word",
            entity_id=WORD_ID,
            script=PunjabiScript.SHAHMUKHI,
            actor="operator-1",
            force=True,
            cascade_dependents=False,
        )

    # Last script on published parent without dependents: blocked without --force, allowed with it.
    session.execute.side_effect = [
        _scalar_res(pub_word),
        _scalar_res(pub_word_script),
        _scalar_res([]),
        _scalar_res([pub_word_script]),
    ]
    with pytest.raises(UnpublishBlockedError, match="without --force"):
        await unpublish_script(
            session,
            entity_type="word",
            entity_id=WORD_ID,
            script=PunjabiScript.SHAHMUKHI,
            actor="operator-1",
            force=False,
            cascade_dependents=False,
        )

    session.execute.side_effect = [
        _scalar_res(pub_word),
        _scalar_res(pub_word_script),
        _scalar_res([]),
        _scalar_res([pub_word_script]),
    ]
    changes = await unpublish_script(
        session,
        entity_type="word",
        entity_id=WORD_ID,
        script=PunjabiScript.SHAHMUKHI,
        actor="operator-1",
        force=True,
        cascade_dependents=False,
    )
    assert pub_word.is_published is True
    assert pub_word_script.is_published is False
    assert len(changes) == 1

    # Parent unpublish refuses when published sentence exists.
    pub_sent = ExampleSentence(
        id=SENT_ID,
        word_id=WORD_ID,
        difficulty_level=DifficultyLevel.BEGINNER,
        sort_order=1,
        english_translation="Drink water.",
        is_published=True,
    )
    session.execute.side_effect = [
        _scalar_res(pub_word),
        _scalar_res([pub_sent]),
        _scalar_res([]),
    ]
    with pytest.raises(UnpublishBlockedError, match="blocked by published dependents"):
        await unpublish_parent(
            session,
            entity_type="word",
            entity_id=WORD_ID,
            actor="operator-1",
            cascade_dependents=False,
        )


@pytest.mark.anyio
@pytest.mark.parametrize("bad_actor", [None, "", "   "])
async def test_publishing_operations_reject_missing_or_blank_actor_before_db_writes(
    bad_actor: str | None,
) -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    with pytest.raises(PublishValidationError, match="Actor identity must be non-empty"):
        await publish_script(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=PunjabiScript.SHAHMUKHI,
            actor=bad_actor,  # type: ignore[arg-type]
        )
    with pytest.raises(PublishValidationError, match="Actor identity must be non-empty"):
        await publish_parent(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            actor=bad_actor,  # type: ignore[arg-type]
        )
    with pytest.raises(PublishValidationError, match="Actor identity must be non-empty"):
        await unpublish_script(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=PunjabiScript.SHAHMUKHI,
            actor=bad_actor,  # type: ignore[arg-type]
        )
    with pytest.raises(PublishValidationError, match="Actor identity must be non-empty"):
        await unpublish_parent(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            actor=bad_actor,  # type: ignore[arg-type]
        )

    session.execute.assert_not_awaited()
    session.add.assert_not_called()


def test_publishing_cli_requires_actor_handles_validation_and_db_errors(
    capsys: pytest.CaptureFixture[str],
) -> None:
    parser = build_parser()
    for missing_actor_argv in (
        [
            "publish-script",
            "--entity-type",
            "lesson",
            "--entity-id",
            str(LESSON_ID),
            "--script",
            "shahmukhi",
            "--dry-run",
        ],
        ["publish", "--entity-type", "lesson", "--entity-id", str(LESSON_ID), "--dry-run"],
        [
            "unpublish-script",
            "--entity-type",
            "lesson",
            "--entity-id",
            str(LESSON_ID),
            "--script",
            "shahmukhi",
            "--dry-run",
        ],
        ["unpublish", "--entity-type", "lesson", "--entity-id", str(LESSON_ID), "--dry-run"],
        [
            "unpublish",
            "--entity-type",
            "lesson",
            "--entity-id",
            str(LESSON_ID),
            "--actor",
            "operator-1",
            "--force",
            "--dry-run",
        ],
    ):
        with pytest.raises(SystemExit):
            parser.parse_args(missing_actor_argv)

    tx = AsyncMock()
    tx.is_active = True
    session = AsyncMock(spec=AsyncSession)
    session.begin = AsyncMock(return_value=tx)

    session_cm = AsyncMock()
    session_cm.__aenter__.return_value = session
    session_cm.__aexit__.return_value = False
    factory = MagicMock(return_value=session_cm)
    engine = SimpleNamespace(dispose=AsyncMock())

    fake_change = [
        SimpleNamespace(
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=None,
            field="is_published",
            old_value=False,
            new_value=True,
            reason="Publish lesson",
        )
    ]

    with (
        patch("app.modules.learning.publishing.cli.get_settings", return_value=Settings()),
        patch("app.modules.learning.publishing.cli.create_publish_engine", return_value=engine),
        patch("app.modules.learning.publishing.cli.create_session_factory", return_value=factory),
        patch(
            "app.modules.learning.publishing.cli.validate_publisher_role",
            new=AsyncMock(return_value="lokvirsa_publisher"),
        ),
        patch(
            "app.modules.learning.publishing.cli.publish_parent",
            new=AsyncMock(return_value=fake_change),
        ),
    ):
        code = main(
            [
                "publish",
                "--entity-type",
                "lesson",
                "--entity-id",
                str(LESSON_ID),
                "--actor",
                "operator-1",
                "--dry-run",
            ]
        )

    assert code == 0
    tx.rollback.assert_awaited_once()
    tx.commit.assert_not_awaited()
    out = capsys.readouterr().out
    assert "DRY-RUN: 1 change(s):" in out

    # SQLAlchemyError / OSError is caught, rolled back, and sanitized (no secret URL leaked).
    tx.reset_mock()
    with (
        patch("app.modules.learning.publishing.cli.get_settings", return_value=Settings()),
        patch("app.modules.learning.publishing.cli.create_publish_engine", return_value=engine),
        patch("app.modules.learning.publishing.cli.create_session_factory", return_value=factory),
        patch(
            "app.modules.learning.publishing.cli.validate_publisher_role",
            new=AsyncMock(
                side_effect=OperationalError(
                    "SELECT 1", {}, Exception("postgresql+asyncpg://user:supersecret@10.0.0.5/db")
                )
            ),
        ),
    ):
        err_code = main(
            [
                "publish",
                "--entity-type",
                "lesson",
                "--entity-id",
                str(LESSON_ID),
                "--actor",
                "operator-1",
                "--apply",
            ]
        )

    assert err_code == 1
    tx.rollback.assert_awaited_once()
    tx.commit.assert_not_awaited()
    err_out = capsys.readouterr().err
    assert "Database error (OperationalError)" in err_out
    assert "supersecret" not in err_out
    assert "10.0.0.5" not in err_out

    # Malformed environment config raises pydantic.ValidationError -> clean exit 1, no secret.
    with patch(
        "app.modules.learning.publishing.cli.get_settings",
        side_effect=lambda: Settings(publish_database_url="postgres://secret:pw@host/db"),
    ):
        cfg_code = main(
            [
                "publish",
                "--entity-type",
                "lesson",
                "--entity-id",
                str(LESSON_ID),
                "--actor",
                "operator-1",
                "--dry-run",
            ]
        )
    assert cfg_code == 1
    cfg_err = capsys.readouterr().err
    assert "Configuration error (ValidationError)" in cfg_err
    assert "secret" not in cfg_err
    assert "pw@host" not in cfg_err
