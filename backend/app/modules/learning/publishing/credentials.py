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

_PROTECTED_TABLE_NAMES: tuple[str, ...] = tuple(
    tbl.split(".", 1)[1] for tbl, _ in _REQUIRED_TABLE_PRIVILEGES
)

_REQUIRED_RLS_POLICIES: tuple[tuple[str, str], ...] = tuple(
    (tbl.split(".", 1)[1], cmd.strip())
    for tbl, privs in _REQUIRED_TABLE_PRIVILEGES
    for cmd in privs.split(",")
)


class PublishCredentialError(RuntimeError):
    """Raised when PUBLISH_DATABASE_URL is missing or lacks least-privilege editorial role."""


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
    """Verify the connected role is least-privilege, non-public, and has RLS + table grants."""
    if not session.in_transaction():
        raise RuntimeError("validate_publisher_role must execute inside an active transaction.")

    priv_exprs = ", ".join(
        f"has_table_privilege(current_user, '{tbl}', '{priv}') AS priv_{idx}"
        for idx, (tbl, priv) in enumerate(_REQUIRED_TABLE_PRIVILEGES)
    )
    policy_values = ", ".join(
        f"('{tbl}', '{cmd}')" for tbl, cmd in _REQUIRED_RLS_POLICIES
    )
    row = (
        await session.execute(
            text(
                "SELECT "
                "current_user, "
                "pg_has_role(current_user, 'anon', 'member') AS is_anon, "
                "pg_has_role(current_user, 'authenticated', 'member') AS is_authenticated, "
                "r.rolsuper, "
                "r.rolbypassrls, "
                "EXISTS ("
                "    SELECT 1 "
                "    FROM pg_class AS c "
                "    JOIN pg_namespace AS n ON n.oid = c.relnamespace "
                "    WHERE n.nspname = 'public' "
                "      AND c.relname = ANY(:protected_tables) "
                "      AND pg_has_role(current_user, c.relowner, 'member')"
                ") AS owns_protected_table, "
                "("
                "    SELECT count(*) "
                f"    FROM (VALUES {policy_values}) AS req(tbl, cmd) "
                "    WHERE EXISTS ("
                "        SELECT 1 "
                "        FROM pg_policies AS p "
                "        WHERE p.schemaname = 'public' "
                "          AND p.tablename = req.tbl "
                "          AND p.cmd = req.cmd "
                "          AND current_user = ANY(p.roles)"
                "    )"
                ") AS matched_rls_policies, "
                f"{priv_exprs} "
                "FROM pg_roles AS r "
                "WHERE r.rolname = current_user"
            ),
            {"protected_tables": list(_PROTECTED_TABLE_NAMES)},
        )
    ).one_or_none()

    if row is None:
        raise PublishCredentialError(
            "Unable to verify database role metadata for editorial publishing."
        )

    role_name = str(row[0])
    is_anon = bool(row[1])
    is_authenticated = bool(row[2])
    is_superuser = bool(row[3])
    has_bypassrls = bool(row[4])
    owns_protected_table = bool(row[5])
    matched_rls_policies = int(row[6])

    if role_name in {"anon", "authenticated"} or is_anon or is_authenticated:
        raise PublishCredentialError(
            f"Database role '{role_name}' is not permitted to perform publishing writes."
        )
    if is_superuser:
        raise PublishCredentialError(
            f"Database role '{role_name}' is a superuser and is not permitted for "
            "editorial publishing."
        )
    if has_bypassrls:
        raise PublishCredentialError(
            f"Database role '{role_name}' has BYPASSRLS and is not permitted for "
            "editorial publishing."
        )
    if owns_protected_table:
        raise PublishCredentialError(
            f"Database role '{role_name}' owns protected content tables and is not permitted "
            "for editorial publishing."
        )
    if matched_rls_policies < len(_REQUIRED_RLS_POLICIES):
        raise PublishCredentialError(
            f"Database role '{role_name}' is missing required editorial RLS policies "
            f"({matched_rls_policies}/{len(_REQUIRED_RLS_POLICIES)} present)."
        )

    missing_tables = [
        f"{tbl} ({priv})"
        for idx, (tbl, priv) in enumerate(_REQUIRED_TABLE_PRIVILEGES)
        if not bool(row[7 + idx])
    ]
    if missing_tables:
        raise PublishCredentialError(
            f"Database role '{role_name}' lacks required privileges on: "
            f"{', '.join(missing_tables)}."
        )

    return role_name
