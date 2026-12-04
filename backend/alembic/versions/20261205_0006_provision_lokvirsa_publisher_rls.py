"""Provision least-privilege lokvirsa_publisher role, grants, and RLS policies.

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

_RW_TABLES: tuple[str, ...] = (
    "learning_categories",
    "learning_category_scripts",
    "alphabet_letters",
    "alphabet_letter_scripts",
    "vocabulary_words",
    "vocabulary_word_scripts",
    "example_sentences",
    "example_sentence_scripts",
    "lessons",
    "lesson_scripts",
)


def upgrade() -> None:
    # Provision role without LOGIN/password in version control; operator sets LOGIN + secret.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lokvirsa_publisher') THEN
                CREATE ROLE lokvirsa_publisher
                    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO lokvirsa_publisher;")

    for table in _RW_TABLES:
        op.execute(f"GRANT SELECT, UPDATE ON TABLE public.{table} TO lokvirsa_publisher;")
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

    for table in reversed(_RW_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_publisher_update ON public.{table};")
        op.execute(f"DROP POLICY IF EXISTS {table}_publisher_select ON public.{table};")
        op.execute(f"REVOKE SELECT, UPDATE ON TABLE public.{table} FROM lokvirsa_publisher;")

    op.execute("REVOKE USAGE ON SCHEMA public FROM lokvirsa_publisher;")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_roles
                WHERE rolname = 'lokvirsa_publisher'
                  AND NOT rolcanlogin
            ) THEN
                DROP ROLE lokvirsa_publisher;
            END IF;
        END
        $$;
        """
    )
