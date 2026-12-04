"""Provision least-privilege lokvirsa_publisher role, column grants, and RLS policies.

Revision ID: 20261205_0006
Revises: 20261205_0005
Create Date: 2026-12-05 02:32:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261205_0006"
down_revision: str | None = "20261205_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PARENT_TABLES: tuple[str, ...] = (
    "learning_categories",
    "alphabet_letters",
    "vocabulary_words",
    "example_sentences",
    "lessons",
)

_SCRIPT_TABLES: tuple[str, ...] = (
    "learning_category_scripts",
    "alphabet_letter_scripts",
    "vocabulary_word_scripts",
    "example_sentence_scripts",
    "lesson_scripts",
)

_PARENT_UPDATE_COLS = "is_published, updated_at"
_SCRIPT_UPDATE_COLS = (
    "review_status, is_published, review_notes, reviewed_by, reviewed_at, updated_at"
)


def upgrade() -> None:
    # Provision NOLOGIN role if absent; fail closed if an existing role is unsafe.
    op.execute(
        """
        DO $$
        DECLARE
            existing_unsafe boolean;
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lokvirsa_publisher') THEN
                CREATE ROLE lokvirsa_publisher
                    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT;
            ELSE
                SELECT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb)
                INTO existing_unsafe
                FROM pg_roles
                WHERE rolname = 'lokvirsa_publisher';

                IF existing_unsafe THEN
                    RAISE EXCEPTION
                        'Pre-existing lokvirsa_publisher role has unsafe attributes '
                        '(SUPERUSER/BYPASSRLS/CREATEROLE/CREATEDB).';
                END IF;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO lokvirsa_publisher;")

    for table in _PARENT_TABLES:
        op.execute(f"GRANT SELECT ON TABLE public.{table} TO lokvirsa_publisher;")
        op.execute(
            f"GRANT UPDATE ({_PARENT_UPDATE_COLS}) ON TABLE public.{table} TO lokvirsa_publisher;"
        )
        op.execute(
            f"""
            CREATE POLICY {table}_publisher_select
            ON public.{table}
            FOR SELECT
            TO lokvirsa_publisher
            USING (true);
            """
        )
        op.execute(
            f"""
            CREATE POLICY {table}_publisher_update
            ON public.{table}
            FOR UPDATE
            TO lokvirsa_publisher
            USING (true)
            WITH CHECK (true);
            """
        )

    for table in _SCRIPT_TABLES:
        op.execute(f"GRANT SELECT ON TABLE public.{table} TO lokvirsa_publisher;")
        op.execute(
            f"GRANT UPDATE ({_SCRIPT_UPDATE_COLS}) ON TABLE public.{table} TO lokvirsa_publisher;"
        )
        op.execute(
            f"""
            CREATE POLICY {table}_publisher_select
            ON public.{table}
            FOR SELECT
            TO lokvirsa_publisher
            USING (true);
            """
        )
        op.execute(
            f"""
            CREATE POLICY {table}_publisher_update
            ON public.{table}
            FOR UPDATE
            TO lokvirsa_publisher
            USING (true)
            WITH CHECK (true);
            """
        )

    op.execute("GRANT SELECT ON TABLE public.lesson_steps TO lokvirsa_publisher;")
    op.execute(
        """
        CREATE POLICY lesson_steps_publisher_select
        ON public.lesson_steps
        FOR SELECT
        TO lokvirsa_publisher
        USING (true);
        """
    )

    op.execute("GRANT SELECT, INSERT ON TABLE public.editorial_audit_logs TO lokvirsa_publisher;")
    op.execute(
        """
        CREATE POLICY editorial_audit_logs_publisher_select
        ON public.editorial_audit_logs
        FOR SELECT
        TO lokvirsa_publisher
        USING (true);
        """
    )
    op.execute(
        """
        CREATE POLICY editorial_audit_logs_publisher_insert
        ON public.editorial_audit_logs
        FOR INSERT
        TO lokvirsa_publisher
        WITH CHECK (true);
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS editorial_audit_logs_publisher_insert "
        "ON public.editorial_audit_logs;"
    )
    op.execute(
        "DROP POLICY IF EXISTS editorial_audit_logs_publisher_select "
        "ON public.editorial_audit_logs;"
    )
    op.execute(
        "REVOKE SELECT, INSERT ON TABLE public.editorial_audit_logs FROM lokvirsa_publisher;"
    )

    op.execute("DROP POLICY IF EXISTS lesson_steps_publisher_select ON public.lesson_steps;")
    op.execute("REVOKE SELECT ON TABLE public.lesson_steps FROM lokvirsa_publisher;")

    for table in reversed(_SCRIPT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_publisher_update ON public.{table};")
        op.execute(f"DROP POLICY IF EXISTS {table}_publisher_select ON public.{table};")
        op.execute(
            f"REVOKE UPDATE ({_SCRIPT_UPDATE_COLS}) ON TABLE public.{table} "
            "FROM lokvirsa_publisher;"
        )
        op.execute(f"REVOKE SELECT ON TABLE public.{table} FROM lokvirsa_publisher;")

    for table in reversed(_PARENT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_publisher_update ON public.{table};")
        op.execute(f"DROP POLICY IF EXISTS {table}_publisher_select ON public.{table};")
        op.execute(
            f"REVOKE UPDATE ({_PARENT_UPDATE_COLS}) ON TABLE public.{table} "
            "FROM lokvirsa_publisher;"
        )
        op.execute(f"REVOKE SELECT ON TABLE public.{table} FROM lokvirsa_publisher;")

    op.execute("REVOKE USAGE ON SCHEMA public FROM lokvirsa_publisher;")
    # Intentionally preserve lokvirsa_publisher role on downgrade so pre-existing
    # or operator-managed role accounts are never dropped automatically.
