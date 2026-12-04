"""Create structured lessons foundation tables with RLS policies.

Revision ID: 20261204_0003
Revises: 20261202_0002
Create Date: 2026-12-04 22:45:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261204_0003"
down_revision: str | None = "20261202_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LESSON_STEP_TYPE_ENUM = postgresql.ENUM(
    "letter_intro",
    "word_card",
    "sentence_practice",
    name="lesson_step_type",
    schema="public",
    create_type=False,
)

# Reuses existing enums from 20261202_0001 and 20261202_0002; never recreated.
_DIFFICULTY_LEVEL_ENUM = postgresql.ENUM(
    "beginner",
    "intermediate",
    "advanced",
    name="difficulty_level",
    schema="public",
    create_type=False,
)

_PUNJABI_SCRIPT_ENUM = postgresql.ENUM(
    "shahmukhi",
    "gurmukhi",
    "roman",
    name="punjabi_script",
    schema="public",
    create_type=False,
)

_LESSON_TABLES: tuple[str, ...] = (
    "lessons",
    "lesson_scripts",
    "lesson_steps",
)


def upgrade() -> None:
    step_type_create = postgresql.ENUM(
        "letter_intro",
        "word_card",
        "sentence_practice",
        name="lesson_step_type",
        schema="public",
    )
    step_type_create.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "lessons",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column(
            "difficulty_level",
            _DIFFICULTY_LEVEL_ENUM,
            server_default=sa.text("'beginner'"),
            nullable=False,
        ),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "estimated_minutes",
            sa.SmallInteger(),
            server_default=sa.text("5"),
            nullable=False,
        ),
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
        sa.CheckConstraint("estimated_minutes > 0", name="estimated_minutes_positive"),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["public.learning_categories.id"],
            name="fk_lessons_category_id_learning_categories",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lessons"),
        sa.UniqueConstraint("slug", name="uq_lessons_slug"),
        schema="public",
    )
    op.create_index(
        "ix_lessons_is_published_category_id_sort_order",
        "lessons",
        ["is_published", "category_id", "sort_order"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "lesson_scripts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("script", _PUNJABI_SCRIPT_ENUM, nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=True),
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
            ["lesson_id"],
            ["public.lessons.id"],
            name="fk_lesson_scripts_lesson_id_lessons",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lesson_scripts"),
        sa.UniqueConstraint("lesson_id", "script", name="uq_lesson_scripts_lesson_id_script"),
        schema="public",
    )
    op.create_index(
        "ix_lesson_scripts_script",
        "lesson_scripts",
        ["script"],
        unique=False,
        schema="public",
    )

    op.create_table(
        "lesson_steps",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("step_type", _LESSON_STEP_TYPE_ENUM, nullable=False),
        sa.Column("letter_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("word_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("sentence_id", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.CheckConstraint("step_order >= 0", name="step_order_non_negative"),
        sa.CheckConstraint(
            "(step_type = 'letter_intro' AND letter_id IS NOT NULL "
            "AND word_id IS NULL AND sentence_id IS NULL) OR "
            "(step_type = 'word_card' AND word_id IS NOT NULL "
            "AND letter_id IS NULL AND sentence_id IS NULL) OR "
            "(step_type = 'sentence_practice' AND sentence_id IS NOT NULL "
            "AND letter_id IS NULL AND word_id IS NULL)",
            name="step_target_matches_type",
        ),
        sa.ForeignKeyConstraint(
            ["lesson_id"],
            ["public.lessons.id"],
            name="fk_lesson_steps_lesson_id_lessons",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["letter_id"],
            ["public.alphabet_letters.id"],
            name="fk_lesson_steps_letter_id_alphabet_letters",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["word_id"],
            ["public.vocabulary_words.id"],
            name="fk_lesson_steps_word_id_vocabulary_words",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["sentence_id"],
            ["public.example_sentences.id"],
            name="fk_lesson_steps_sentence_id_example_sentences",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lesson_steps"),
        sa.UniqueConstraint("lesson_id", "step_order", name="uq_lesson_steps_lesson_id_step_order"),
        schema="public",
    )
    op.create_index(
        "ix_lesson_steps_letter_id",
        "lesson_steps",
        ["letter_id"],
        unique=False,
        schema="public",
    )
    op.create_index(
        "ix_lesson_steps_word_id",
        "lesson_steps",
        ["word_id"],
        unique=False,
        schema="public",
    )
    op.create_index(
        "ix_lesson_steps_sentence_id",
        "lesson_steps",
        ["sentence_id"],
        unique=False,
        schema="public",
    )

    for table in _LESSON_TABLES:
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

    op.execute(
        """
        CREATE POLICY lessons_select_published
        ON public.lessons
        FOR SELECT
        TO anon, authenticated
        USING (is_published = true);
        """
    )
    op.execute(
        """
        CREATE POLICY lesson_scripts_select_published
        ON public.lesson_scripts
        FOR SELECT
        TO anon, authenticated
        USING (
            EXISTS (
                SELECT 1
                FROM public.lessons AS parent
                WHERE parent.id = lesson_scripts.lesson_id
                  AND parent.is_published = true
            )
        );
        """
    )
    op.execute(
        """
        CREATE POLICY lesson_steps_select_published
        ON public.lesson_steps
        FOR SELECT
        TO anon, authenticated
        USING (
            EXISTS (
                SELECT 1
                FROM public.lessons AS parent
                WHERE parent.id = lesson_steps.lesson_id
                  AND parent.is_published = true
            )
            AND (
                (
                    lesson_steps.letter_id IS NOT NULL
                    AND EXISTS (
                        SELECT 1
                        FROM public.alphabet_letters AS l
                        WHERE l.id = lesson_steps.letter_id
                          AND l.is_published = true
                    )
                )
                OR (
                    lesson_steps.word_id IS NOT NULL
                    AND EXISTS (
                        SELECT 1
                        FROM public.vocabulary_words AS w
                        WHERE w.id = lesson_steps.word_id
                          AND w.is_published = true
                    )
                )
                OR (
                    lesson_steps.sentence_id IS NOT NULL
                    AND EXISTS (
                        SELECT 1
                        FROM public.example_sentences AS s
                        WHERE s.id = lesson_steps.sentence_id
                          AND s.is_published = true
                    )
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS lesson_steps_select_published ON public.lesson_steps;")
    op.execute("DROP POLICY IF EXISTS lesson_scripts_select_published ON public.lesson_scripts;")
    op.execute("DROP POLICY IF EXISTS lessons_select_published ON public.lessons;")

    for table in reversed(_LESSON_TABLES):
        op.execute(f"REVOKE SELECT ON TABLE public.{table} FROM anon, authenticated;")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_set_updated_at ON public.{table};")

    op.drop_index("ix_lesson_steps_sentence_id", table_name="lesson_steps", schema="public")
    op.drop_index("ix_lesson_steps_word_id", table_name="lesson_steps", schema="public")
    op.drop_index("ix_lesson_steps_letter_id", table_name="lesson_steps", schema="public")
    op.drop_table("lesson_steps", schema="public")

    op.drop_index("ix_lesson_scripts_script", table_name="lesson_scripts", schema="public")
    op.drop_table("lesson_scripts", schema="public")

    op.drop_index(
        "ix_lessons_is_published_category_id_sort_order",
        table_name="lessons",
        schema="public",
    )
    op.drop_table("lessons", schema="public")

    step_type_drop = postgresql.ENUM(
        "letter_intro",
        "word_card",
        "sentence_practice",
        name="lesson_step_type",
        schema="public",
    )
    step_type_drop.drop(op.get_bind(), checkfirst=True)
