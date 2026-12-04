"""Add structured reviewer columns and durable editorial_audit_logs table.

Revision ID: 20261205_0005
Revises: 20261205_0004
Create Date: 2026-12-05 00:52:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261205_0005"
down_revision: str | None = "20261205_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PUNJABI_SCRIPT_ENUM = postgresql.ENUM(
    "shahmukhi",
    "gurmukhi",
    "roman",
    name="punjabi_script",
    schema="public",
    create_type=False,
)

_SCRIPT_TABLES: tuple[str, ...] = (
    "learning_category_scripts",
    "alphabet_letter_scripts",
    "vocabulary_word_scripts",
    "example_sentence_scripts",
    "lesson_scripts",
)


def upgrade() -> None:
    for table in _SCRIPT_TABLES:
        op.add_column(
            table,
            sa.Column("reviewed_by", sa.String(length=120), nullable=True),
            schema="public",
        )
        op.add_column(
            table,
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            schema="public",
        )
        op.create_check_constraint(
            "approved_requires_reviewer",
            table,
            "review_status != 'approved' OR ("
            "reviewed_by IS NOT NULL AND char_length(btrim(reviewed_by)) > 0 "
            "AND reviewed_at IS NOT NULL)",
            schema="public",
        )

    op.create_table(
        "editorial_audit_logs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("script", _PUNJABI_SCRIPT_ENUM, nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("field_name", sa.String(length=32), nullable=False),
        sa.Column("old_value", sa.String(length=64), nullable=False),
        sa.Column("new_value", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=120), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(btrim(actor)) > 0", name="actor_not_blank"),
        sa.PrimaryKeyConstraint("id", name="pk_editorial_audit_logs"),
        schema="public",
    )
    op.create_index(
        "ix_editorial_audit_logs_entity",
        "editorial_audit_logs",
        ["entity_type", "entity_id", "created_at"],
        unique=False,
        schema="public",
    )
    op.execute("ALTER TABLE public.editorial_audit_logs ENABLE ROW LEVEL SECURITY;")
    op.execute("REVOKE ALL ON TABLE public.editorial_audit_logs FROM PUBLIC;")
    op.execute("REVOKE ALL ON TABLE public.editorial_audit_logs FROM anon, authenticated;")


def downgrade() -> None:
    # Fail closed before any DDL if audit history, reviewer metadata, or approved state exists.
    # Dropping reviewed_by/reviewed_at while approved rows remain would also break re-upgrade.
    script_checks = "\n            ".join(
        f"IF EXISTS (SELECT 1 FROM public.{table} "
        "WHERE review_status = 'approved' OR reviewed_by IS NOT NULL OR reviewed_at IS NOT NULL) "
        "THEN RAISE EXCEPTION 'Refusing 20261205_0005 downgrade: "
        f"public.{table} contains approved rows or reviewer metadata.'; END IF;"
        for table in _SCRIPT_TABLES
    )
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.editorial_audit_logs) THEN
                RAISE EXCEPTION
                    'Refusing 20261205_0005 downgrade: public.editorial_audit_logs is non-empty.';
            END IF;
            {script_checks}
        END
        $$;
        """
    )

    op.execute("ALTER TABLE public.editorial_audit_logs DISABLE ROW LEVEL SECURITY;")
    op.drop_index(
        "ix_editorial_audit_logs_entity",
        table_name="editorial_audit_logs",
        schema="public",
    )
    op.drop_table("editorial_audit_logs", schema="public")

    for table in reversed(_SCRIPT_TABLES):
        op.drop_constraint(
            "approved_requires_reviewer",
            table,
            schema="public",
            type_="check",
        )
        op.drop_column(table, "reviewed_at", schema="public")
        op.drop_column(table, "reviewed_by", schema="public")
