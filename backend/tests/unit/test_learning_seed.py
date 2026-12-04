from unittest.mock import AsyncMock, MagicMock

import pytest
from app.modules.learning.models import DifficultyLevel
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
    select_result = MagicMock()
    select_result.all.return_value = slug_rows

    insert_result = MagicMock()
    insert_result.rowcount = 1

    # 8 category inserts + 1 slug lookup + remaining inserts
    session.execute.side_effect = [insert_result] * 8 + [select_result] + [insert_result] * 500

    result = await seed_learning_dataset(session, dataset)
    assert result.categories_inserted == 8

    for call in session.execute.await_args_list:
        sql = str(call.args[0])
        if sql.startswith("INSERT"):
            assert "ON CONFLICT DO NOTHING" in sql
            if "is_published" in sql:
                params = call.args[0].compile().params
                assert params["is_published"] is False


def test_seed_cli_dry_run_and_disallows_publish_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main(["--dry-run"])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "Dry-run validation passed" in captured.out

    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--publish"])
    with pytest.raises(SystemExit):
        parser.parse_args(["--sync-existing"])
