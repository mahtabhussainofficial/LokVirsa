"""Create Kids Zone learning foundation tables with RLS policies.

Revision ID: 20261202_0002
Revises: 20261202_0001
Create Date: 2026-12-02 21:20:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261202_0002"
down_revision: str | None = "20261202_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DIFFICULTY_LEVEL_ENUM = postgresql.ENUM(
    "beginner",
    "intermediate",
    "advanced",
    name="difficulty_level",
    schema="public",
    create_type=False,
)

# Reuses existing public.punjabi_script enum from 20261202_0001; never recreated.
_PUNJABI_SCRIPT_ENUM = postgresql.ENUM(
    "shahmukhi",
    "gurmukhi",
    "roman",
    name="punjabi_script",
    schema="public",
    create_type=False,
)

_LEARNING_TABLES: tuple[str, ...] = (
    "learning_categories",
    "learning_category_scripts",
    "alphabet_letters",
    "alphabet_letter_scripts",
    "vocabulary_words",
    "vocabulary_word_scripts",
    "example_sentences",
    "example_sentence_scripts",
)

_CORE_TABLES: tuple[str, ...] = (
    "learning_categories",
    "alphabet_letters",
    "vocabulary_words",
    "example_sentences",
)

_CHILD_SCRIPT_PARENT_MAP: tuple[tuple[str, str, str], ...] = (
    ("learning_category_scripts", "learning_categories", "category_id"),
    ("alphabet_letter_scripts", "alphabet_letters", "letter_id"),
    ("vocabulary_word_scripts", "vocabulary_words", "word_id"),
    ("example_sentence_scripts", "example_sentences", "sentence_id"),
)


def upgrade() -> None:
    difficulty_level_create = postgresql.ENUM(
        "beginner",
        "intermediate",
        "advanced",
        name="difficulty_level",
        schema="public",
    )
    difficulty_level_create.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "learning_categories",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column(
            "difficulty_level",
            _DIFFICULTY_LEVEL_ENUM,
            server_default=sa.text("'beginner'"),
            nullable=False,
        ),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("icon_path", sa.String(length=512), nullable=True),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(btrim(slug)) > 0", name="slug_not_blank"),
        sa.CheckConstraint("sort_order >= 0", name="sort_order_non_negative"),
        sa.PrimaryKeyConstraint("id", name="pk_learning_categories"),
        sa.UniqueConstraint("slug", name="uq_learning_categories_slug"),
        schema="public",
    )
    op.create_index(
        "ix_learning_categories_is_published_sort_order",
        "learning_categories",
        ["is_published", "sort_order"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "learning_category_scripts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("script", _PUNJABI_SCRIPT_ENUM, nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(btrim(title)) > 0", name="title_not_blank"),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["public.learning_categories.id"],
            name="fk_learning_category_scripts_category_id_learning_categories",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_learning_category_scripts"),
        sa.UniqueConstraint(
            "category_id",
            "script",
            name="uq_learning_category_scripts_category_id_script",
        ),
        schema="public",
    )
    op.create_index(
        "ix_learning_category_scripts_script",
        "learning_category_scripts",
        ["script"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "alphabet_letters",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ipa", sa.String(length=64), nullable=True),
        sa.Column(
            "difficulty_level",
            _DIFFICULTY_LEVEL_ENUM,
            server_default=sa.text("'beginner'"),
            nullable=False,
        ),
        sa.Column("audio_path", sa.String(length=512), nullable=True),
        sa.Column("image_path", sa.String(length=512), nullable=True),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["public.learning_categories.id"],
            name="fk_alphabet_letters_category_id_learning_categories",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_alphabet_letters"),
        schema="public",
    )
    op.create_index(
        "ix_alphabet_letters_category_id_is_published",
        "alphabet_letters",
        ["category_id", "is_published"],
        unique=False,
        schema="public",
    )
    op.create_index(
        "ix_alphabet_letters_difficulty_level_is_published",
        "alphabet_letters",
        ["difficulty_level", "is_published"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "alphabet_letter_scripts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("letter_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("script", _PUNJABI_SCRIPT_ENUM, nullable=False),
        sa.Column("character", sa.String(length=16), nullable=False),
        sa.Column("letter_name", sa.String(length=64), nullable=False),
        sa.Column("letter_order", sa.Integer(), nullable=False),
        sa.Column("pronunciation_note", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(btrim(character)) > 0", name="character_not_blank"),
        sa.CheckConstraint("char_length(btrim(letter_name)) > 0", name="letter_name_not_blank"),
        sa.CheckConstraint("letter_order >= 0", name="letter_order_non_negative"),
        sa.ForeignKeyConstraint(
            ["letter_id"],
            ["public.alphabet_letters.id"],
            name="fk_alphabet_letter_scripts_letter_id_alphabet_letters",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_alphabet_letter_scripts"),
        sa.UniqueConstraint(
            "letter_id",
            "script",
            name="uq_alphabet_letter_scripts_letter_id_script",
        ),
        schema="public",
    )
    op.create_index(
        "ix_alphabet_letter_scripts_script_letter_order",
        "alphabet_letter_scripts",
        ["script", "letter_order"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "vocabulary_words",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "difficulty_level",
            _DIFFICULTY_LEVEL_ENUM,
            server_default=sa.text("'beginner'"),
            nullable=False,
        ),
        sa.Column("part_of_speech", sa.String(length=50), nullable=True),
        sa.Column("english_meaning", sa.String(length=255), nullable=False),
        sa.Column("ipa", sa.String(length=100), nullable=True),
        sa.Column("audio_path", sa.String(length=512), nullable=True),
        sa.Column("image_path", sa.String(length=512), nullable=True),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(btrim(english_meaning)) > 0",
            name="english_meaning_not_blank",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["public.learning_categories.id"],
            name="fk_vocabulary_words_category_id_learning_categories",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_vocabulary_words"),
        schema="public",
    )
    op.create_index(
        "ix_vocabulary_words_category_id_is_published",
        "vocabulary_words",
        ["category_id", "is_published"],
        unique=False,
        schema="public",
    )
    op.create_index(
        "ix_vocabulary_words_difficulty_level_is_published",
        "vocabulary_words",
        ["difficulty_level", "is_published"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "vocabulary_word_scripts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("word_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("script", _PUNJABI_SCRIPT_ENUM, nullable=False),
        sa.Column("word_text", sa.String(length=120), nullable=False),
        sa.Column("starting_letter_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("pronunciation_note", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(btrim(word_text)) > 0", name="word_text_not_blank"),
        sa.ForeignKeyConstraint(
            ["word_id"],
            ["public.vocabulary_words.id"],
            name="fk_vocabulary_word_scripts_word_id_vocabulary_words",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["starting_letter_id"],
            ["public.alphabet_letters.id"],
            name="fk_vocabulary_word_scripts_starting_letter_id_alphabet_letters",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_vocabulary_word_scripts"),
        sa.UniqueConstraint("word_id", "script", name="uq_vocabulary_word_scripts_word_id_script"),
        schema="public",
    )
    op.create_index(
        "ix_vocabulary_word_scripts_script",
        "vocabulary_word_scripts",
        ["script"],
        unique=False,
        schema="public",
    )
    op.create_index(
        "ix_vocabulary_word_scripts_starting_letter_id",
        "vocabulary_word_scripts",
        ["starting_letter_id"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "example_sentences",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("word_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "difficulty_level",
            _DIFFICULTY_LEVEL_ENUM,
            server_default=sa.text("'beginner'"),
            nullable=False,
        ),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("english_translation", sa.String(length=500), nullable=False),
        sa.Column("audio_path", sa.String(length=512), nullable=True),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(btrim(english_translation)) > 0",
            name="english_translation_not_blank",
        ),
        sa.CheckConstraint("sort_order >= 0", name="sort_order_non_negative"),
        sa.ForeignKeyConstraint(
            ["word_id"],
            ["public.vocabulary_words.id"],
            name="fk_example_sentences_word_id_vocabulary_words",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_example_sentences"),
        schema="public",
    )
    op.create_index(
        "ix_example_sentences_word_id_is_published_sort_order",
        "example_sentences",
        ["word_id", "is_published", "sort_order"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "example_sentence_scripts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("sentence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("script", _PUNJABI_SCRIPT_ENUM, nullable=False),
        sa.Column("sentence_text", sa.String(length=500), nullable=False),
        sa.Column("pronunciation_note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(btrim(sentence_text)) > 0",
            name="sentence_text_not_blank",
        ),
        sa.ForeignKeyConstraint(
            ["sentence_id"],
            ["public.example_sentences.id"],
            name="fk_example_sentence_scripts_sentence_id_example_sentences",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_example_sentence_scripts"),
        sa.UniqueConstraint(
            "sentence_id",
            "script",
            name="uq_example_sentence_scripts_sentence_id_script",
        ),
        schema="public",
    )
    op.create_index(
        "ix_example_sentence_scripts_script",
        "example_sentence_scripts",
        ["script"],
        unique=False,
        schema="public",
    )

    for table in _LEARNING_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_set_updated_at
            BEFORE UPDATE ON public.{table}
            FOR EACH ROW
            EXECUTE FUNCTION public.set_updated_at();
            """
        )
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"REVOKE ALL ON TABLE public.{table} FROM PUBLIC;")
        op.execute(f"GRANT SELECT ON TABLE public.{table} TO anon, authenticated;")

    for table in _CORE_TABLES:
        op.execute(
            f"""
            CREATE POLICY {table}_select_published
            ON public.{table}
            FOR SELECT
            TO anon, authenticated
            USING (is_published = true);
            """
        )

    for child_table, parent_table, fk_col in _CHILD_SCRIPT_PARENT_MAP:
        op.execute(
            f"""
            CREATE POLICY {child_table}_select_published
            ON public.{child_table}
            FOR SELECT
            TO anon, authenticated
            USING (
                EXISTS (
                    SELECT 1
                    FROM public.{parent_table} AS parent
                    WHERE parent.id = {child_table}.{fk_col}
                      AND parent.is_published = true
                )
            );
            """
        )


def downgrade() -> None:
    for child_table, _, _ in reversed(_CHILD_SCRIPT_PARENT_MAP):
        op.execute(f"DROP POLICY IF EXISTS {child_table}_select_published ON public.{child_table};")

    for table in reversed(_CORE_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_select_published ON public.{table};")

    for table in reversed(_LEARNING_TABLES):
        op.execute(f"REVOKE SELECT ON TABLE public.{table} FROM anon, authenticated;")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_set_updated_at ON public.{table};")

    op.drop_index(
        "ix_example_sentence_scripts_script",
        table_name="example_sentence_scripts",
        schema="public",
    )
    op.drop_table("example_sentence_scripts", schema="public")

    op.drop_index(
        "ix_example_sentences_word_id_is_published_sort_order",
        table_name="example_sentences",
        schema="public",
    )
    op.drop_table("example_sentences", schema="public")

    op.drop_index(
        "ix_vocabulary_word_scripts_starting_letter_id",
        table_name="vocabulary_word_scripts",
        schema="public",
    )
    op.drop_index(
        "ix_vocabulary_word_scripts_script",
        table_name="vocabulary_word_scripts",
        schema="public",
    )
    op.drop_table("vocabulary_word_scripts", schema="public")

    op.drop_index(
        "ix_vocabulary_words_difficulty_level_is_published",
        table_name="vocabulary_words",
        schema="public",
    )
    op.drop_index(
        "ix_vocabulary_words_category_id_is_published",
        table_name="vocabulary_words",
        schema="public",
    )
    op.drop_table("vocabulary_words", schema="public")

    op.drop_index(
        "ix_alphabet_letter_scripts_script_letter_order",
        table_name="alphabet_letter_scripts",
        schema="public",
    )
    op.drop_table("alphabet_letter_scripts", schema="public")

    op.drop_index(
        "ix_alphabet_letters_difficulty_level_is_published",
        table_name="alphabet_letters",
        schema="public",
    )
    op.drop_index(
        "ix_alphabet_letters_category_id_is_published",
        table_name="alphabet_letters",
        schema="public",
    )
    op.drop_table("alphabet_letters", schema="public")

    op.drop_index(
        "ix_learning_category_scripts_script",
        table_name="learning_category_scripts",
        schema="public",
    )
    op.drop_table("learning_category_scripts", schema="public")

    op.drop_index(
        "ix_learning_categories_is_published_sort_order",
        table_name="learning_categories",
        schema="public",
    )
    op.drop_table("learning_categories", schema="public")

    difficulty_level_drop = postgresql.ENUM(
        "beginner",
        "intermediate",
        "advanced",
        name="difficulty_level",
        schema="public",
    )
    difficulty_level_drop.drop(op.get_bind(), checkfirst=True)
