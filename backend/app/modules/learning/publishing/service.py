from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.learning.models import ReviewStatus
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


def _require_transaction(session: AsyncSession) -> None:
    if not session.in_transaction():
        raise RuntimeError("Publishing operations must run inside an active transaction.")


def _require_non_empty_actor(actor: str | None, *, label: str = "Actor") -> str:
    if actor is None or not actor.strip():
        raise PublishValidationError(f"{label} identity must be non-empty.")
    return actor.strip()


def _parse_change_value(field_name: str, raw: object) -> str | bool:
    if field_name == "is_published":
        lowered = str(raw).strip().lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    return str(raw)


def _rows_to_planned_changes(rows: list[Any]) -> list[PlannedChange]:
    changes: list[PlannedChange] = []
    seen: set[tuple[str, UUID, PunjabiScript | None, str]] = set()
    for row in rows:
        entity_type = str(row[0])
        entity_id = row[1] if isinstance(row[1], UUID) else UUID(str(row[1]))
        raw_script = row[2]
        script = PunjabiScript(str(raw_script)) if raw_script is not None else None
        field_name = str(row[3])
        key = (entity_type, entity_id, script, field_name)
        if key in seen:
            continue
        seen.add(key)
        changes.append(
            PlannedChange(
                entity_type=entity_type,
                entity_id=entity_id,
                script=script,
                field=field_name,
                old_value=_parse_change_value(field_name, row[4]),
                new_value=_parse_change_value(field_name, row[5]),
                reason=str(row[6]),
            )
        )
    return changes


def _raise_mapped_db_error(exc: DBAPIError) -> None:
    msg = str(getattr(exc, "orig", exc))
    if "INVALID_REVIEW_TRANSITION:" in msg:
        detail = msg.split("INVALID_REVIEW_TRANSITION:", 1)[1].splitlines()[0].strip()
        raise InvalidReviewTransitionError(detail) from exc
    if "UNPUBLISH_BLOCKED:" in msg:
        detail = msg.split("UNPUBLISH_BLOCKED:", 1)[1].splitlines()[0].strip()
        raise UnpublishBlockedError(detail) from exc
    if "PUBLISH_VALIDATION:" in msg:
        detail = msg.split("PUBLISH_VALIDATION:", 1)[1].splitlines()[0].strip()
        raise PublishValidationError(detail) from exc


async def _call_publishing_routine(
    session: AsyncSession,
    sql: str,
    params: dict[str, Any],
) -> list[PlannedChange]:
    try:
        result = await session.execute(text(sql), params)
        rows = list(result.all())
    except DBAPIError as exc:
        _raise_mapped_db_error(exc)
        raise
    return _rows_to_planned_changes(rows)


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
    """Transition a script row's review_status via the DB-enforced publishing routine."""
    _require_transaction(session)
    reviewer_clean = _require_non_empty_actor(reviewer, label="Reviewer")
    return await _call_publishing_routine(
        session,
        "SELECT entity_type, entity_id, script, field_name, old_value, new_value, reason "
        "FROM public.editorial_transition_script_review("
        "    :entity_type, "
        "    :entity_id, "
        "    CAST(:script AS public.punjabi_script), "
        "    CAST(:to_status AS public.review_status), "
        "    :reviewer, "
        "    :notes, "
        "    :force, "
        "    :cascade_dependents"
        ")",
        {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "script": script.value,
            "to_status": to_status.value,
            "reviewer": reviewer_clean,
            "notes": notes,
            "force": force,
            "cascade_dependents": cascade_dependents,
        },
    )


async def publish_script(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    script: PunjabiScript,
    actor: str,
) -> list[PlannedChange]:
    """Publish an approved script translation via the DB-enforced publishing routine."""
    _require_transaction(session)
    actor_clean = _require_non_empty_actor(actor)
    return await _call_publishing_routine(
        session,
        "SELECT entity_type, entity_id, script, field_name, old_value, new_value, reason "
        "FROM public.editorial_publish_script("
        "    :entity_type, "
        "    :entity_id, "
        "    CAST(:script AS public.punjabi_script), "
        "    :actor"
        ")",
        {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "script": script.value,
            "actor": actor_clean,
        },
    )


async def publish_parent(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    actor: str,
) -> list[PlannedChange]:
    """Publish a parent entity via the DB-enforced publishing routine."""
    _require_transaction(session)
    actor_clean = _require_non_empty_actor(actor)
    return await _call_publishing_routine(
        session,
        "SELECT entity_type, entity_id, script, field_name, old_value, new_value, reason "
        "FROM public.editorial_publish_parent(:entity_type, :entity_id, :actor)",
        {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "actor": actor_clean,
        },
    )


async def unpublish_script(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    script: PunjabiScript,
    actor: str,
    force: bool = False,
    cascade_dependents: bool = False,
) -> list[PlannedChange]:
    """Unpublish a script translation via the DB-enforced publishing routine."""
    _require_transaction(session)
    actor_clean = _require_non_empty_actor(actor)
    return await _call_publishing_routine(
        session,
        "SELECT entity_type, entity_id, script, field_name, old_value, new_value, reason "
        "FROM public.editorial_unpublish_script("
        "    :entity_type, "
        "    :entity_id, "
        "    CAST(:script AS public.punjabi_script), "
        "    :actor, "
        "    :force, "
        "    :cascade_dependents"
        ")",
        {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "script": script.value,
            "actor": actor_clean,
            "force": force,
            "cascade_dependents": cascade_dependents,
        },
    )


async def unpublish_parent(
    session: AsyncSession,
    *,
    entity_type: EntityType,
    entity_id: UUID,
    actor: str,
    cascade_dependents: bool = False,
) -> list[PlannedChange]:
    """Unpublish a parent entity via the DB-enforced publishing routine."""
    _require_transaction(session)
    actor_clean = _require_non_empty_actor(actor)
    return await _call_publishing_routine(
        session,
        "SELECT entity_type, entity_id, script, field_name, old_value, new_value, reason "
        "FROM public.editorial_unpublish_parent("
        "    :entity_type, "
        "    :entity_id, "
        "    :actor, "
        "    :cascade_dependents"
        ")",
        {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "actor": actor_clean,
            "cascade_dependents": cascade_dependents,
        },
    )
