from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.config import Settings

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

_PARENT_UPDATE_COLUMNS: tuple[str, ...] = ("is_published", "updated_at")
_SCRIPT_UPDATE_COLUMNS: tuple[str, ...] = (
    "review_status",
    "is_published",
    "review_notes",
    "reviewed_by",
    "reviewed_at",
    "updated_at",
)

# Content/structural columns that the publisher role must NOT have UPDATE privilege on.
_FORBIDDEN_UPDATE_COLUMNS: tuple[tuple[str, str], ...] = (
    ("learning_categories", "slug"),
    ("learning_category_scripts", "title"),
    ("alphabet_letters", "category_id"),
    ("alphabet_letter_scripts", "character"),
    ("vocabulary_words", "english_meaning"),
    ("vocabulary_word_scripts", "word_text"),
    ("example_sentences", "english_translation"),
    ("example_sentence_scripts", "sentence_text"),
    ("lessons", "slug"),
    ("lesson_scripts", "title"),
)

_PROTECTED_TABLE_NAMES: tuple[str, ...] = (
    *_PARENT_TABLES,
    *_SCRIPT_TABLES,
    "lesson_steps",
    "editorial_audit_logs",
)

# Exact expected (tablename, policyname, cmd) tuples.
_EXPECTED_RLS_POLICIES: dict[tuple[str, str], str] = {
    **{(tbl, f"{tbl}_publisher_select"): "SELECT" for tbl in _PARENT_TABLES},
    **{(tbl, f"{tbl}_publisher_update"): "UPDATE" for tbl in _PARENT_TABLES},
    **{(tbl, f"{tbl}_publisher_select"): "SELECT" for tbl in _SCRIPT_TABLES},
    **{(tbl, f"{tbl}_publisher_update"): "UPDATE" for tbl in _SCRIPT_TABLES},
    ("lesson_steps", "lesson_steps_publisher_select"): "SELECT",
    ("editorial_audit_logs", "editorial_audit_logs_publisher_select"): "SELECT",
    ("editorial_audit_logs", "editorial_audit_logs_publisher_insert"): "INSERT",
}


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


def _normalize_pg_expr(expr: object) -> str | None:
    if expr is None:
        return None
    cleaned = str(expr).strip()
    while cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = cleaned[1:-1].strip()
    return cleaned.lower()


async def validate_publisher_role(session: AsyncSession) -> str:
    """Verify role attributes, memberships, column-level grants, and exact RLS policies."""
    if not session.in_transaction():
        raise RuntimeError("validate_publisher_role must execute inside an active transaction.")

    select_checks = ", ".join(
        f"has_table_privilege(current_user, 'public.{tbl}', 'SELECT') AS sel_{idx}"
        for idx, tbl in enumerate(_PROTECTED_TABLE_NAMES)
    )
    allowed_col_pairs = [
        *((tbl, col) for tbl in _PARENT_TABLES for col in _PARENT_UPDATE_COLUMNS),
        *((tbl, col) for tbl in _SCRIPT_TABLES for col in _SCRIPT_UPDATE_COLUMNS),
    ]
    allowed_col_checks = ", ".join(
        f"has_column_privilege(current_user, 'public.{tbl}', '{col}', 'UPDATE') AS acol_{idx}"
        for idx, (tbl, col) in enumerate(allowed_col_pairs)
    )
    forbidden_col_checks = ", ".join(
        f"has_column_privilege(current_user, 'public.{tbl}', '{col}', 'UPDATE') AS fcol_{idx}"
        for idx, (tbl, col) in enumerate(_FORBIDDEN_UPDATE_COLUMNS)
    )
    forbidden_tbl_checks = ", ".join(
        f"has_table_privilege(current_user, 'public.{tbl}', 'DELETE') AS del_{idx}"
        for idx, tbl in enumerate(_PROTECTED_TABLE_NAMES)
    )

    role_row = (
        await session.execute(
            text(
                "SELECT "
                "current_user, "
                "r.rolsuper, "
                "r.rolbypassrls, "
                "r.rolcreaterole, "
                "r.rolcreatedb, "
                "EXISTS ("
                "    SELECT 1 FROM pg_roles AS g "
                "    WHERE (g.rolsuper OR g.rolbypassrls "
                "           OR g.rolname IN ('anon', 'authenticated', 'service_role')) "
                "      AND pg_has_role(current_user, g.oid, 'member')"
                ") AS has_unsafe_membership, "
                "EXISTS ("
                "    SELECT 1 FROM pg_class AS c "
                "    JOIN pg_namespace AS n ON n.oid = c.relnamespace "
                "    WHERE n.nspname = 'public' "
                "      AND c.relname = ANY(:protected_tables) "
                "      AND pg_has_role(current_user, c.relowner, 'member')"
                ") AS owns_protected_table, "
                "has_table_privilege(current_user, 'public.editorial_audit_logs', 'INSERT') "
                "AS can_insert_audit, "
                "has_table_privilege(current_user, 'public.lesson_steps', 'UPDATE') "
                "AS can_update_steps, "
                f"{select_checks}, "
                f"{allowed_col_checks}, "
                f"{forbidden_col_checks}, "
                f"{forbidden_tbl_checks} "
                "FROM pg_roles AS r "
                "WHERE r.rolname = current_user"
            ),
            {"protected_tables": list(_PROTECTED_TABLE_NAMES)},
        )
    ).one_or_none()

    if role_row is None:
        raise PublishCredentialError(
            "Unable to verify database role metadata for editorial publishing."
        )

    role_name = str(role_row[0])
    is_superuser = bool(role_row[1])
    has_bypassrls = bool(role_row[2])
    can_create_role = bool(role_row[3])
    can_create_db = bool(role_row[4])
    has_unsafe_membership = bool(role_row[5])
    owns_protected_table = bool(role_row[6])
    can_insert_audit = bool(role_row[7])
    can_update_steps = bool(role_row[8])

    if role_name in {"anon", "authenticated", "service_role"} or has_unsafe_membership:
        raise PublishCredentialError(
            f"Database role '{role_name}' has disallowed role membership for publishing."
        )
    if is_superuser or has_bypassrls or can_create_role or can_create_db:
        raise PublishCredentialError(
            f"Database role '{role_name}' has excessive privileges "
            "(SUPERUSER/BYPASSRLS/CREATEROLE/CREATEDB)."
        )
    if owns_protected_table:
        raise PublishCredentialError(
            f"Database role '{role_name}' owns protected content tables and is not permitted."
        )
    if not can_insert_audit or can_update_steps:
        raise PublishCredentialError(
            f"Database role '{role_name}' violates audit-insert or read-only lesson_steps grants."
        )

    offset = 9
    n_tbl = len(_PROTECTED_TABLE_NAMES)
    n_acol = len(allowed_col_pairs)
    n_fcol = len(_FORBIDDEN_UPDATE_COLUMNS)

    missing_select = [
        _PROTECTED_TABLE_NAMES[i] for i in range(n_tbl) if not bool(role_row[offset + i])
    ]
    offset += n_tbl
    missing_acol = [
        f"{allowed_col_pairs[i][0]}.{allowed_col_pairs[i][1]}"
        for i in range(n_acol)
        if not bool(role_row[offset + i])
    ]
    offset += n_acol
    excess_fcol = [
        f"{_FORBIDDEN_UPDATE_COLUMNS[i][0]}.{_FORBIDDEN_UPDATE_COLUMNS[i][1]}"
        for i in range(n_fcol)
        if bool(role_row[offset + i])
    ]
    offset += n_fcol
    excess_del = [
        _PROTECTED_TABLE_NAMES[i] for i in range(n_tbl) if bool(role_row[offset + i])
    ]

    if missing_select or missing_acol:
        raise PublishCredentialError(
            f"Database role '{role_name}' lacks required SELECT or workflow UPDATE privileges."
        )
    if excess_fcol or excess_del:
        raise PublishCredentialError(
            f"Database role '{role_name}' has excessive content UPDATE or DELETE privileges: "
            f"{', '.join(excess_fcol + excess_del)}."
        )

    # Verify exact RLS policies (names, commands, permissive, roles, USING, WITH CHECK).
    policy_rows = (
        await session.execute(
            text(
                "SELECT tablename, policyname, cmd, permissive, roles, qual, with_check "
                "FROM pg_policies "
                "WHERE schemaname = 'public' "
                "  AND tablename = ANY(:protected_tables) "
                "  AND current_user = ANY(roles)"
            ),
            {"protected_tables": list(_PROTECTED_TABLE_NAMES)},
        )
    ).all()

    seen_policies: dict[tuple[str, str], str] = {}
    for tablename, policyname, cmd, permissive, roles, qual, with_check in policy_rows:
        key = (str(tablename), str(policyname))
        expected_cmd = _EXPECTED_RLS_POLICIES.get(key)
        if expected_cmd is None or str(cmd) != expected_cmd:
            raise PublishCredentialError(
                f"Unexpected or mismatched RLS policy '{policyname}' ({cmd}) on '{tablename}'."
            )
        if key in seen_policies:
            raise PublishCredentialError(
                f"Duplicate RLS policy '{policyname}' on '{tablename}'."
            )
        if str(permissive).upper() != "PERMISSIVE":
            raise PublishCredentialError(
                f"RLS policy '{policyname}' on '{tablename}' must be PERMISSIVE."
            )
        if list(roles) != [role_name]:
            raise PublishCredentialError(
                f"RLS policy '{policyname}' on '{tablename}' must target only '{role_name}'."
            )

        norm_qual = _normalize_pg_expr(qual)
        norm_check = _normalize_pg_expr(with_check)
        if expected_cmd == "SELECT" and (norm_qual != "true" or norm_check is not None):
            raise PublishCredentialError(
                f"RLS SELECT policy '{policyname}' on '{tablename}' has unexpected expression."
            )
        if expected_cmd == "UPDATE" and (norm_qual != "true" or norm_check != "true"):
            raise PublishCredentialError(
                f"RLS UPDATE policy '{policyname}' on '{tablename}' has unexpected expression."
            )
        if expected_cmd == "INSERT" and (norm_qual is not None or norm_check != "true"):
            raise PublishCredentialError(
                f"RLS INSERT policy '{policyname}' on '{tablename}' has unexpected expression."
            )
        seen_policies[key] = str(cmd)

    if set(seen_policies.keys()) != set(_EXPECTED_RLS_POLICIES.keys()):
        missing = sorted(
            f"{t}.{p}" for (t, p) in set(_EXPECTED_RLS_POLICIES.keys()) - set(seen_policies.keys())
        )
        raise PublishCredentialError(
            f"Database role '{role_name}' is missing required RLS policies: {', '.join(missing)}."
        )

    return role_name
