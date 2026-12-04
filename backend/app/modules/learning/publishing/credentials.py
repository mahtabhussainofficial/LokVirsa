from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.config import Settings

_REQUIRED_TABLE_PRIVILEGES: tuple[tuple[str, str], ...] = (
    ("public.learning_categories", "SELECT, UPDATE"),
    ("public.learning_category_scripts", "SELECT, UPDATE"),
    ("public.alphabet_letters", "SELECT, UPDATE"),
    ("public.alphabet_letter_scripts", "SELECT, UPDATE"),
    ("public.vocabulary_words", "SELECT, UPDATE"),
    ("public.vocabulary_word_scripts", "SELECT, UPDATE"),
    ("public.example_sentences", "SELECT, UPDATE"),
    ("public.example_sentence_scripts", "SELECT, UPDATE"),
    ("public.lessons", "SELECT, UPDATE"),
    ("public.lesson_scripts", "SELECT, UPDATE"),
    ("public.lesson_steps", "SELECT"),
    ("public.editorial_audit_logs", "SELECT, INSERT"),
)


class PublishCredentialError(RuntimeError):
    """Raised when PUBLISH_DATABASE_URL is missing or lacks editorial privileges."""


def create_publish_engine(settings: Settings) -> AsyncEngine:
    """Create an AsyncEngine strictly from PUBLISH_DATABASE_URL (never DATABASE_URL)."""
    if settings.publish_database_url is None:
        raise PublishCredentialError(
            "PUBLISH_DATABASE_URL is required for editorial publishing operations; "
            "runtime DATABASE_URL is never used."
        )

    return create_async_engine(
        settings.publish_database_url.get_secret_value(),
        echo=settings.db_echo,
        pool_pre_ping=True,
        connect_args={"statement_cache_size": settings.db_statement_cache_size},
    )


async def validate_publisher_role(session: AsyncSession) -> str:
    """Verify the connected database role is non-public and has exact editorial privileges."""
    if not session.in_transaction():
        raise RuntimeError("validate_publisher_role must execute inside an active transaction.")

    priv_exprs = ", ".join(
        f"has_table_privilege(current_user, '{tbl}', '{priv}') AS priv_{idx}"
        for idx, (tbl, priv) in enumerate(_REQUIRED_TABLE_PRIVILEGES)
    )
    row = (
        await session.execute(
            text(
                "SELECT "
                "current_user, "
                "pg_has_role(current_user, 'anon', 'member') AS is_anon, "
                "pg_has_role(current_user, 'authenticated', 'member') AS is_authenticated, "
                f"{priv_exprs}"
            )
        )
    ).one()

    role_name = str(row[0])
    is_anon = bool(row[1])
    is_authenticated = bool(row[2])

    if role_name in {"anon", "authenticated"} or is_anon or is_authenticated:
        raise PublishCredentialError(
            f"Database role '{role_name}' is not permitted to perform publishing writes."
        )

    missing_tables = [
        f"{tbl} ({priv})"
        for idx, (tbl, priv) in enumerate(_REQUIRED_TABLE_PRIVILEGES)
        if not bool(row[3 + idx])
    ]
    if missing_tables:
        raise PublishCredentialError(
            f"Database role '{role_name}' lacks required privileges on: "
            f"{', '.join(missing_tables)}."
        )

    return role_name
