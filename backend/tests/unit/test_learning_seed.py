import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.modules.learning.models import DifficultyLevel, ReviewStatus
from app.modules.learning.seed.cli import DEFAULT_DATA_DIR, build_parser, main
from app.modules.learning.seed.loader import (
    count_items_needing_review,
    deterministic_seed_uuid,
    seed_learning_dataset,
)
from app.modules.learning.seed.validator import (
    SeedDataset,
    load_and_validate_seed_dataset,
)
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession


def test_real_seed_dataset_is_valid_and_has_expected_counts() -> None:
    dataset = load_and_validate_seed_dataset(DEFAULT_DATA_DIR)

    assert len(dataset.categories) == 8
    penti = [a for a in dataset.alphabets if a.group == "penti_akhri"]
    pair_bindi = [a for a in dataset.alphabets if a.group == "pair_bindi"]
    shahmukhi = [a for a in dataset.alphabets if a.group == "shahmukhi_core"]

    assert len(penti) == 35
    assert all(a.difficulty_level == DifficultyLevel.BEGINNER for a in penti)
    assert len(pair_bindi) == 6
    assert all(a.difficulty_level == DifficultyLevel.INTERMEDIATE for a in pair_bindi)
    assert len(shahmukhi) >= 35
    assert all(a.needs_review is True for a in shahmukhi)

    assert 30 <= len(dataset.vocabulary) <= 50
    assert all(len(w.sentences) >= 1 for w in dataset.vocabulary)
    assert len(dataset.lessons) == 3
    assert sum(len(lesson.steps) for lesson in dataset.lessons) == 10
    assert count_items_needing_review(dataset) > 0


def test_deterministic_seed_uuid_is_stable() -> None:
    first = deterministic_seed_uuid("word:apple")
    second = deterministic_seed_uuid("word:apple")
    other = deterministic_seed_uuid("word:mango")

    assert first == second
    assert first != other
    assert first.version == 5


def test_validator_rejects_non_nfc_duplicate_order_and_bad_references() -> None:
    nfd_char = "\u0627\u0653"  # Decomposed Alif + Maddah (NFC is آ \u0622)
    base_cat = {
        "logical_key": "category:alpha",
        "slug": "alpha",
        "sort_order": 1,
        "scripts": {
            "shahmukhi": {"title": "الف"},
            "gurmukhi": {"title": "ਅੱਖਰ"},
            "roman": {"title": "Alpha"},
        },
    }

    # Non-NFC character rejected
    with pytest.raises(ValidationError, match="NFC"):
        SeedDataset.model_validate(
            {
                "categories": [base_cat],
                "alphabets": [
                    {
                        "logical_key": "letter:shahmukhi:alif_madd",
                        "category_slug": "alpha",
                        "group": "shahmukhi_core",
                        "scripts": {
                            "shahmukhi": {
                                "character": nfd_char,
                                "letter_name": "Alif Madd",
                                "letter_order": 1,
                            }
                        },
                    }
                ],
                "vocabulary": [],
            }
        )

    # Duplicate letter_order within same script rejected
    with pytest.raises(ValidationError, match="Duplicate letter_order"):
        SeedDataset.model_validate(
            {
                "categories": [base_cat],
                "alphabets": [
                    {
                        "logical_key": "letter:gurmukhi:one",
                        "category_slug": "alpha",
                        "group": "penti_akhri",
                        "scripts": {
                            "gurmukhi": {
                                "character": "ੳ",
                                "letter_name": "Ura",
                                "letter_order": 1,
                            }
                        },
                    },
                    {
                        "logical_key": "letter:gurmukhi:two",
                        "category_slug": "alpha",
                        "group": "penti_akhri",
                        "scripts": {
                            "gurmukhi": {
                                "character": "ਅ",
                                "letter_name": "Aira",
                                "letter_order": 1,
                            }
                        },
                    },
                ],
                "vocabulary": [],
            }
        )

    # Wrong-script starting_letter_key rejected
    with pytest.raises(ValidationError, match="does not define script"):
        SeedDataset.model_validate(
            {
                "categories": [base_cat],
                "alphabets": [
                    {
                        "logical_key": "letter:gurmukhi:ura",
                        "category_slug": "alpha",
                        "group": "penti_akhri",
                        "scripts": {
                            "gurmukhi": {
                                "character": "ੳ",
                                "letter_name": "Ura",
                                "letter_order": 1,
                            }
                        },
                    }
                ],
                "vocabulary": [
                    {
                        "logical_key": "word:test",
                        "category_slug": "alpha",
                        "english_meaning": "Test",
                        "scripts": {
                            "shahmukhi": {
                                "word_text": "ٹیسٹ",
                                "starting_letter_key": "letter:gurmukhi:ura",
                            },
                            "gurmukhi": {"word_text": "ਟੈਸਟ"},
                            "roman": {"word_text": "Test"},
                        },
                    }
                ],
            }
        )


@pytest.mark.anyio
async def test_seed_loader_requires_transaction_and_uses_on_conflict_draft_only() -> None:
    dataset = load_and_validate_seed_dataset(DEFAULT_DATA_DIR)
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = False

    with pytest.raises(RuntimeError, match="active transaction"):
        await seed_learning_dataset(session, dataset)

    session.in_transaction.return_value = True
    slug_rows = [(c.slug, deterministic_seed_uuid(c.logical_key)) for c in dataset.categories]
    lesson_slug_rows = [
        (lesson.slug, deterministic_seed_uuid(lesson.logical_key)) for lesson in dataset.lessons
    ]
    cat_select_result = MagicMock()
    cat_select_result.all.return_value = slug_rows
    lesson_select_result = MagicMock()
    lesson_select_result.all.return_value = lesson_slug_rows

    insert_result = MagicMock()
    insert_result.rowcount = 1

    async def _fake_execute(stmt: object) -> MagicMock:
        sql = str(stmt)
        if sql.startswith("SELECT"):
            if "FROM public.lessons" in sql:
                return lesson_select_result
            return cat_select_result
        return insert_result

    session.execute.side_effect = _fake_execute

    result = await seed_learning_dataset(session, dataset)
    assert result.categories_inserted == 8
    assert result.lessons_inserted == 3
    assert result.lesson_scripts_inserted == 5
    assert result.lesson_steps_inserted == 10

    for call in session.execute.await_args_list:
        sql = str(call.args[0])
        if sql.startswith("INSERT"):
            assert "ON CONFLICT DO NOTHING" in sql
            params = call.args[0].compile().params
            if "is_published" in sql:
                assert params["is_published"] is False
            if "review_status" in sql:
                assert params["review_status"] == ReviewStatus.DRAFT


def test_seed_cli_dry_run_and_disallows_publish_flag(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    with patch("app.modules.learning.seed.cli.DatabaseManager") as db_mgr_cls:
        exit_code = main(["--dry-run"])
    db_mgr_cls.assert_not_called()
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "Dry-run validation passed" in captured.out
    assert "lessons=3" in captured.out
    assert "lesson_steps=10" in captured.out

    # Invalid lesson JSON prints clear error and returns 1 without DB writes.
    (tmp_path / "categories.json").write_text("[]", encoding="utf-8")
    (tmp_path / "alphabets.json").write_text("[]", encoding="utf-8")
    (tmp_path / "vocabulary.json").write_text("[]", encoding="utf-8")
    (tmp_path / "lessons.json").write_text(
        json.dumps([{"logical_key": "lesson:bad", "slug": "bad", "category_slug": "missing"}]),
        encoding="utf-8",
    )
    bad_code = main(["--dry-run", "--data-dir", str(tmp_path)])
    assert bad_code == 1
    assert "Dry-run validation failed" in capsys.readouterr().err

    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--publish"])
    with pytest.raises(SystemExit):
        parser.parse_args(["--sync-existing"])


def test_lesson_seed_validation_rules() -> None:
    base_payload = {
        "categories": [
            {
                "logical_key": "category:alpha",
                "slug": "alpha",
                "sort_order": 1,
                "scripts": {
                    "shahmukhi": {"title": "الف"},
                    "gurmukhi": {"title": "ਅੱਖਰ"},
                    "roman": {"title": "Alpha"},
                },
            }
        ],
        "alphabets": [
            {
                "logical_key": "letter:gurmukhi:ura",
                "category_slug": "alpha",
                "group": "penti_akhri",
                "scripts": {
                    "gurmukhi": {
                        "character": "ੳ",
                        "letter_name": "Ura",
                        "letter_order": 1,
                    }
                },
            }
        ],
        "vocabulary": [
            {
                "logical_key": "word:water",
                "category_slug": "alpha",
                "english_meaning": "Water",
                "scripts": {
                    "shahmukhi": {"word_text": "پانی"},
                    "gurmukhi": {"word_text": "ਪਾਣੀ"},
                    "roman": {"word_text": "Paani"},
                },
                "sentences": [
                    {
                        "logical_key": "sentence:water:1",
                        "sort_order": 1,
                        "english_translation": "Clean water.",
                        "scripts": {
                            "shahmukhi": {"sentence_text": "صاف پانی۔"},
                            "gurmukhi": {"sentence_text": "ਸਾਫ਼ ਪਾਣੀ।"},
                            "roman": {"sentence_text": "Saaf paani."},
                        },
                    }
                ],
            }
        ],
    }

    # Wrong target type for letter_intro rejected.
    with pytest.raises(ValidationError, match="unknown letter"):
        SeedDataset.model_validate(
            {
                **base_payload,
                "lessons": [
                    {
                        "logical_key": "lesson:one",
                        "slug": "lesson-one",
                        "category_slug": "alpha",
                        "sort_order": 1,
                        "scripts": {"gurmukhi": {"title": "ਪਾਠ"}},
                        "steps": [
                            {
                                "logical_key": "lesson_step:one:1",
                                "step_order": 1,
                                "step_type": "letter_intro",
                                "target_key": "word:water",
                            }
                        ],
                    }
                ],
            }
        )

    # Duplicate step_order rejected.
    with pytest.raises(ValidationError, match="Duplicate step_order"):
        SeedDataset.model_validate(
            {
                **base_payload,
                "lessons": [
                    {
                        "logical_key": "lesson:one",
                        "slug": "lesson-one",
                        "category_slug": "alpha",
                        "sort_order": 1,
                        "scripts": {"gurmukhi": {"title": "ਪਾਠ"}},
                        "steps": [
                            {
                                "logical_key": "lesson_step:one:1",
                                "step_order": 1,
                                "step_type": "letter_intro",
                                "target_key": "letter:gurmukhi:ura",
                            },
                            {
                                "logical_key": "lesson_step:one:2",
                                "step_order": 1,
                                "step_type": "word_card",
                                "target_key": "word:water",
                            },
                        ],
                    }
                ],
            }
        )

    # Target missing a script declared on the lesson rejected.
    with pytest.raises(ValidationError, match="missing lesson scripts"):
        SeedDataset.model_validate(
            {
                **base_payload,
                "lessons": [
                    {
                        "logical_key": "lesson:one",
                        "slug": "lesson-one",
                        "category_slug": "alpha",
                        "sort_order": 1,
                        "scripts": {"roman": {"title": "Lesson One"}},
                        "steps": [
                            {
                                "logical_key": "lesson_step:one:1",
                                "step_order": 1,
                                "step_type": "letter_intro",
                                "target_key": "letter:gurmukhi:ura",
                            }
                        ],
                    }
                ],
            }
        )
