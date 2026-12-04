import argparse
import asyncio
import sys
from pathlib import Path

from pydantic import ValidationError

from app.core.config import get_settings
from app.db.session import DatabaseManager
from app.modules.learning.seed.loader import count_items_needing_review, seed_learning_dataset
from app.modules.learning.seed.validator import load_and_validate_seed_dataset

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate and idempotently seed Kids Zone learning draft data."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate seed JSON files without connecting to or writing to the database.",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Insert missing seed records as drafts (is_published=false) in one transaction.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing categories.json, alphabets.json, and vocabulary.json.",
    )
    return parser


async def _run_apply(data_dir: Path) -> None:
    dataset = load_and_validate_seed_dataset(data_dir)
    settings = get_settings()
    db_manager = DatabaseManager(settings)

    try:
        async with db_manager.session_factory() as session, session.begin():
            result = await seed_learning_dataset(session, dataset)
    finally:
        await db_manager.dispose()

    print(
        "Seed applied (is_published=false): "
        f"categories={result.categories_inserted}, "
        f"alphabets={result.alphabets_inserted}, "
        f"words={result.words_inserted}, "
        f"sentences={result.sentences_inserted}, "
        f"lessons={result.lessons_inserted}, "
        f"lesson_steps={result.lesson_steps_inserted}, "
        f"needs_review_items={result.needs_review_items}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.dry_run:
        try:
            dataset = load_and_validate_seed_dataset(args.data_dir)
        except ValidationError as exc:
            print(f"Dry-run validation failed:\n{exc}", file=sys.stderr)
            return 1
        review_count = count_items_needing_review(dataset)
        lesson_steps_count = sum(len(lesson.steps) for lesson in dataset.lessons)
        print(
            "Dry-run validation passed: "
            f"categories={len(dataset.categories)}, "
            f"alphabets={len(dataset.alphabets)}, "
            f"words={len(dataset.vocabulary)}, "
            f"lessons={len(dataset.lessons)}, "
            f"lesson_steps={lesson_steps_count}, "
            f"needs_review_items={review_count}"
        )
        return 0

    try:
        asyncio.run(_run_apply(args.data_dir))
    except ValidationError as exc:
        print(f"Seed validation failed:\n{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
