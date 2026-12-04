import argparse
import asyncio
import sys
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.session import create_session_factory
from app.modules.learning.models import ReviewStatus
from app.modules.learning.publishing.credentials import (
    PublishCredentialError,
    create_publish_engine,
    validate_publisher_role,
)
from app.modules.learning.publishing.service import (
    EntityType,
    PlannedChange,
    PublishingError,
    publish_parent,
    publish_script,
    transition_script_review,
    unpublish_parent,
    unpublish_script,
)
from app.modules.profiles.models import PunjabiScript

_ENTITY_CHOICES: tuple[EntityType, ...] = ("category", "letter", "word", "sentence", "lesson")
_SCRIPT_CHOICES: tuple[str, ...] = tuple(s.value for s in PunjabiScript)
_REVIEW_CHOICES: tuple[str, ...] = tuple(r.value for r in ReviewStatus)


def _add_mode_flags(parser: argparse.ArgumentParser) -> None:
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print planned changes without committing to the database.",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Execute and commit changes atomically in a single transaction.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Internal editorial review and publishing CLI for LokVirsa learning content."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    review_p = subparsers.add_parser("review", help="Transition a script translation review state.")
    review_p.add_argument("--entity-type", choices=_ENTITY_CHOICES, required=True)
    review_p.add_argument("--entity-id", type=UUID, required=True)
    review_p.add_argument("--script", choices=_SCRIPT_CHOICES, required=True)
    review_p.add_argument("--to-status", choices=_REVIEW_CHOICES, required=True)
    review_p.add_argument("--reviewer", required=True)
    review_p.add_argument("--notes", default=None)
    review_p.add_argument("--force", action="store_true")
    review_p.add_argument("--cascade-dependents", action="store_true")
    _add_mode_flags(review_p)

    pub_s = subparsers.add_parser("publish-script", help="Publish an approved script translation.")
    pub_s.add_argument("--entity-type", choices=_ENTITY_CHOICES, required=True)
    pub_s.add_argument("--entity-id", type=UUID, required=True)
    pub_s.add_argument("--script", choices=_SCRIPT_CHOICES, required=True)
    pub_s.add_argument("--actor", required=True)
    _add_mode_flags(pub_s)

    pub_p = subparsers.add_parser("publish", help="Publish a parent learning entity.")
    pub_p.add_argument("--entity-type", choices=_ENTITY_CHOICES, required=True)
    pub_p.add_argument("--entity-id", type=UUID, required=True)
    pub_p.add_argument("--actor", required=True)
    _add_mode_flags(pub_p)

    unpub_s = subparsers.add_parser("unpublish-script", help="Unpublish a script translation.")
    unpub_s.add_argument("--entity-type", choices=_ENTITY_CHOICES, required=True)
    unpub_s.add_argument("--entity-id", type=UUID, required=True)
    unpub_s.add_argument("--script", choices=_SCRIPT_CHOICES, required=True)
    unpub_s.add_argument(
        "--force",
        action="store_true",
        help="Allow unpublishing the last published script while leaving the parent published.",
    )
    unpub_s.add_argument("--cascade-dependents", action="store_true")
    unpub_s.add_argument("--actor", required=True)
    _add_mode_flags(unpub_s)

    unpub_p = subparsers.add_parser("unpublish", help="Unpublish a parent learning entity.")
    unpub_p.add_argument("--entity-type", choices=_ENTITY_CHOICES, required=True)
    unpub_p.add_argument("--entity-id", type=UUID, required=True)
    unpub_p.add_argument("--cascade-dependents", action="store_true")
    unpub_p.add_argument("--actor", required=True)
    _add_mode_flags(unpub_p)

    return parser


def _format_changes(changes: list[PlannedChange], *, dry_run: bool) -> str:
    prefix = "DRY-RUN" if dry_run else "APPLIED"
    if not changes:
        return f"{prefix}: no changes required."
    lines = [f"{prefix}: {len(changes)} change(s):"]
    for change in changes:
        script_part = f" script={change.script.value}" if change.script else ""
        lines.append(
            f"  - {change.entity_type} id={change.entity_id}{script_part} "
            f"{change.field}: {change.old_value} -> {change.new_value} ({change.reason})"
        )
    return "\n".join(lines)


async def _execute_command(args: argparse.Namespace) -> tuple[str, list[PlannedChange]]:
    settings = get_settings()
    engine = create_publish_engine(settings)
    session_factory = create_session_factory(engine)
    dry_run = bool(args.dry_run)

    try:
        async with session_factory() as session:
            tx = await session.begin()
            try:
                role_name = await validate_publisher_role(session)
                if args.command == "review":
                    changes = await transition_script_review(
                        session,
                        entity_type=args.entity_type,
                        entity_id=args.entity_id,
                        script=PunjabiScript(args.script),
                        to_status=ReviewStatus(args.to_status),
                        reviewer=args.reviewer,
                        notes=args.notes,
                        force=bool(args.force),
                        cascade_dependents=bool(args.cascade_dependents),
                    )
                elif args.command == "publish-script":
                    changes = await publish_script(
                        session,
                        entity_type=args.entity_type,
                        entity_id=args.entity_id,
                        script=PunjabiScript(args.script),
                        actor=args.actor,
                    )
                elif args.command == "publish":
                    changes = await publish_parent(
                        session,
                        entity_type=args.entity_type,
                        entity_id=args.entity_id,
                        actor=args.actor,
                    )
                elif args.command == "unpublish-script":
                    changes = await unpublish_script(
                        session,
                        entity_type=args.entity_type,
                        entity_id=args.entity_id,
                        script=PunjabiScript(args.script),
                        force=bool(args.force),
                        cascade_dependents=bool(args.cascade_dependents),
                        actor=args.actor,
                    )
                else:
                    changes = await unpublish_parent(
                        session,
                        entity_type=args.entity_type,
                        entity_id=args.entity_id,
                        cascade_dependents=bool(args.cascade_dependents),
                        actor=args.actor,
                    )

                if dry_run:
                    await tx.rollback()
                else:
                    await tx.commit()
                return role_name, changes
            except Exception:
                if tx.is_active:
                    await tx.rollback()
                raise
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        role_name, changes = asyncio.run(_execute_command(args))
    except (PublishCredentialError, PublishingError) as exc:
        print(f"Publishing error: {exc}", file=sys.stderr)
        return 1
    except ValidationError as exc:
        print(
            f"Configuration error ({type(exc).__name__}): invalid environment configuration.",
            file=sys.stderr,
        )
        return 1
    except (SQLAlchemyError, OSError) as exc:
        print(
            f"Database error ({type(exc).__name__}): "
            "editorial operation failed and was rolled back.",
            file=sys.stderr,
        )
        return 1

    print(f"Role={role_name}")
    print(_format_changes(changes, dry_run=bool(args.dry_run)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
