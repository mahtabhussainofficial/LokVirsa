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


def test_difficulty_level_enum_values() -> None:
    assert [m.value for m in DifficultyLevel] == ["beginner", "intermediate", "advanced"]


def test_review_status_enum_values() -> None:
    assert [m.value for m in ReviewStatus] == ["draft", "in_review", "approved"]


def test_learning_tables_schema_and_enum_reuse() -> None:
    models = (
        LearningCategory,
        LearningCategoryScript,
        AlphabetLetter,
        AlphabetLetterScript,
        VocabularyWord,
        VocabularyWordScript,
        ExampleSentence,
        ExampleSentenceScript,
    )
    for model in models:
        assert model.__table__.schema == "public"

    script_models = (
        LearningCategoryScript,
        AlphabetLetterScript,
        VocabularyWordScript,
        ExampleSentenceScript,
    )
    for model in script_models:
        script_col = model.__table__.c.script
        assert script_col.type.name == "punjabi_script"
        assert script_col.type.create_type is False

        review_col = model.__table__.c.review_status
        assert review_col.type.name == "review_status"
        assert review_col.type.create_type is True
        assert str(review_col.server_default.arg) == "'draft'"
        assert str(model.__table__.c.is_published.server_default.arg) == "false"
        assert model.__table__.c.review_notes.nullable is True

        table_name = model.__table__.name
        assert f"ck_{table_name}_published_requires_approved" in {
            c.name for c in model.__table__.constraints if c.name
        }
        assert f"ix_{table_name}_script_published_approved" in {
            idx.name for idx in model.__table__.indexes
        }


def test_learning_foreign_keys_unique_constraints_and_indexes() -> None:
    # AlphabetLetterScript owns letter_order + (script, letter_order) index.
    letter_script_table = AlphabetLetterScript.__table__
    assert "letter_order" in letter_script_table.c
    assert "letter_order" not in AlphabetLetter.__table__.c
    assert "ix_alphabet_letter_scripts_script_letter_order" in {
        idx.name for idx in letter_script_table.indexes
    }
    assert "uq_alphabet_letter_scripts_letter_id_script" in {
        c.name for c in letter_script_table.constraints if c.name
    }

    # VocabularyWordScript owns starting_letter_id -> alphabet_letters.id (SET NULL).
    word_script_table = VocabularyWordScript.__table__
    starting_fk = next(iter(word_script_table.c.starting_letter_id.foreign_keys))
    assert starting_fk.target_fullname == "public.alphabet_letters.id"
    assert starting_fk.ondelete == "SET NULL"
    assert "uq_vocabulary_word_scripts_word_id_script" in {
        c.name for c in word_script_table.constraints if c.name
    }

    # ExampleSentence cascades from VocabularyWord.
    sentence_fk = next(iter(ExampleSentence.__table__.c.word_id.foreign_keys))
    assert sentence_fk.target_fullname == "public.vocabulary_words.id"
    assert sentence_fk.ondelete == "CASCADE"

    # LearningCategory slug uniqueness & non-negative sort_order.
    cat_constraints = {c.name for c in LearningCategory.__table__.constraints if c.name}
    assert "uq_learning_categories_slug" in cat_constraints
    assert "ck_learning_categories_sort_order_non_negative" in cat_constraints
