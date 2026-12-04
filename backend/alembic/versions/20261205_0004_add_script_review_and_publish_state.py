"""Add review_status, is_published, triggers, and RLS updates to script tables.

Revision ID: 20261205_0004
Revises: 20261204_0003
Create Date: 2026-12-05 00:08:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261205_0004"
down_revision: str | None = "20261204_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_REVIEW_STATUS_ENUM = postgresql.ENUM(
    "draft",
    "in_review",
    "approved",
    name="review_status",
    schema="public",
    create_type=False,
)

# (script_table, parent_table, fk_col, content_columns)
_SCRIPT_TABLES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "learning_category_scripts",
        "learning_categories",
        "category_id",
        ("script", "title", "description"),
    ),
    (
        "alphabet_letter_scripts",
        "alphabet_letters",
        "letter_id",
        ("script", "character", "letter_name", "letter_order", "pronunciation_note"),
    ),
    (
        "vocabulary_word_scripts",
        "vocabulary_words",
        "word_id",
        ("script", "word_text", "starting_letter_id", "pronunciation_note"),
    ),
    (
        "example_sentence_scripts",
        "example_sentences",
        "sentence_id",
        ("script", "sentence_text", "pronunciation_note"),
    ),
    (
        "lesson_scripts",
        "lessons",
        "lesson_id",
        ("script", "title", "summary"),
    ),
)


def upgrade() -> None:
    review_status_create = postgresql.ENUM(
        "draft",
        "in_review",
        "approved",
        name="review_status",
        schema="public",
    )
    review_status_create.create(op.get_bind(), checkfirst=True)

    for table, parent_table, fk_col, content_cols in _SCRIPT_TABLES:
        op.add_column(
            table,
            sa.Column(
                "review_status",
                _REVIEW_STATUS_ENUM,
                server_default=sa.text("'draft'"),
                nullable=False,
            ),
            schema="public",
        )
        op.add_column(
            table,
            sa.Column(
                "is_published",
                sa.Boolean(),
                server_default=sa.text("false"),
                nullable=False,
            ),
            schema="public",
        )
        op.add_column(
            table,
            sa.Column("review_notes", sa.Text(), nullable=True),
            schema="public",
        )
        op.create_check_constraint(
            "published_requires_approved",
            table,
            "is_published = false OR review_status = 'approved'",
            schema="public",
        )
        op.create_index(
            f"ix_{table}_script_published_approved",
            table,
            ["script"],
            unique=False,
            schema="public",
            postgresql_where=sa.text("is_published = true AND review_status = 'approved'"),
        )

        distinct_checks = " OR ".join(
            f"NEW.{col} IS DISTINCT FROM OLD.{col}" for col in content_cols
        )
        op.execute(
            f"""
            CREATE FUNCTION public.invalidate_{table}_on_content_edit()
            RETURNS TRIGGER
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF {distinct_checks} THEN
                    NEW.review_status := 'draft';
                    NEW.is_published := false;
                END IF;
                RETURN NEW;
            END;
            $$;
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_invalidate_on_content_edit
            BEFORE UPDATE ON public.{table}
            FOR EACH ROW
            EXECUTE FUNCTION public.invalidate_{table}_on_content_edit();
            """
        )

        op.execute(f"DROP POLICY IF EXISTS {table}_select_published ON public.{table};")
        op.execute(
            f"""
            CREATE POLICY {table}_select_published
            ON public.{table}
            FOR SELECT
            TO anon, authenticated
            USING (
                {table}.is_published = true
                AND {table}.review_status = 'approved'
                AND EXISTS (
                    SELECT 1
                    FROM public.{parent_table} AS parent
                    WHERE parent.id = {table}.{fk_col}
                      AND parent.is_published = true
                )
            );
            """
        )


def downgrade() -> None:
    # Fail closed before any DDL if any script table contains rows, because removing
    # review/publish columns and restoring parent-only visibility would expose unreviewed content.
    table_checks = "\n            ".join(
        f"IF EXISTS (SELECT 1 FROM public.{table}) THEN "
        f"RAISE EXCEPTION 'Refusing 20261205_0004 downgrade: public.{table} is non-empty "
        "and rolling back review/publish state would expose unreviewed content.'; END IF;"
        for table, _, _, _ in _SCRIPT_TABLES
    )
    op.execute(
        f"""
        DO $$
        BEGIN
            {table_checks}
        END
        $$;
        """
    )

    for table, parent_table, fk_col, _ in reversed(_SCRIPT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_select_published ON public.{table};")
        op.execute(
            f"""
            CREATE POLICY {table}_select_published
            ON public.{table}
            FOR SELECT
            TO anon, authenticated
            USING (
                EXISTS (
                    SELECT 1
                    FROM public.{parent_table} AS parent
                    WHERE parent.id = {table}.{fk_col}
                      AND parent.is_published = true
                )
            );
            """
        )

        op.execute(
            f"DROP TRIGGER IF EXISTS trg_{table}_invalidate_on_content_edit ON public.{table};"
        )
        op.execute(f"DROP FUNCTION IF EXISTS public.invalidate_{table}_on_content_edit();")
        op.drop_index(
            f"ix_{table}_script_published_approved",
            table_name=table,
            schema="public",
        )
        op.drop_constraint(
            "published_requires_approved",
            table,
            schema="public",
            type_="check",
        )
        op.drop_column(table, "review_notes", schema="public")
        op.drop_column(table, "is_published", schema="public")
        op.drop_column(table, "review_status", schema="public")

    review_status_drop = postgresql.ENUM(
        "draft",
        "in_review",
        "approved",
        name="review_status",
        schema="public",
    )
    review_status_drop.drop(op.get_bind(), checkfirst=True)
