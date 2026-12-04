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

_PUBLIC_CONTENT_TABLES: tuple[str, ...] = (
    *_PARENT_TABLES,
    *_SCRIPT_TABLES,
    "lesson_steps",
)

_PROTECTED_TABLE_NAMES: tuple[str, ...] = (
    *_PUBLIC_CONTENT_TABLES,
    "editorial_audit_logs",
)

_PUBLIC_PUBLISHING_FUNCTIONS: tuple[str, ...] = (
    "public.editorial_transition_script_review("
    "text, uuid, public.punjabi_script, public.review_status, text, text, boolean, boolean)",
    "public.editorial_publish_script(text, uuid, public.punjabi_script, text)",
    "public.editorial_publish_parent(text, uuid, text)",
    "public.editorial_unpublish_script(text, uuid, public.punjabi_script, text, boolean, boolean)",
    "public.editorial_unpublish_parent(text, uuid, text, boolean)",
)

_INTERNAL_PUBLISHING_FUNCTIONS: tuple[str, ...] = (
    "public._editorial_record_audit("
    "text, uuid, public.punjabi_script, text, text, text, text, text, text)",
    "public._editorial_validate_lesson_steps(uuid, public.punjabi_script)",
    "public._editorial_unpublish_parent_impl(text, uuid, text, boolean, text[])",
    "public._editorial_unpublish_script_impl("
    "text, uuid, public.punjabi_script, text, boolean, boolean, text[])",
    "public.prevent_editorial_audit_log_mutation()",
)

_PUBLISHING_FUNCTION_NAMES: tuple[str, ...] = (
    "editorial_transition_script_review",
    "editorial_publish_script",
    "editorial_publish_parent",
    "editorial_unpublish_script",
    "editorial_unpublish_parent",
    "_editorial_record_audit",
    "_editorial_validate_lesson_steps",
    "_editorial_unpublish_parent_impl",
    "_editorial_unpublish_script_impl",
    "prevent_editorial_audit_log_mutation",
)

_FORBIDDEN_TABLE_PRIVS: tuple[str, ...] = (
    "INSERT",
    "UPDATE",
    "DELETE",
    "TRUNCATE",
    "REFERENCES",
    "TRIGGER",
)

# Exact expected publisher SELECT policies (no direct UPDATE/INSERT/DELETE policies).
_EXPECTED_PUBLISHER_POLICIES: dict[tuple[str, str], str] = {
    (tbl, f"{tbl}_publisher_select"): "SELECT" for tbl in _PROTECTED_TABLE_NAMES
}

# Exact expected public-read policies preserved for anon/authenticated.
_EXPECTED_PUBLIC_POLICIES: dict[tuple[str, str], str] = {
    (tbl, f"{tbl}_select_published"): "SELECT" for tbl in _PUBLIC_CONTENT_TABLES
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
    """Verify effective role privileges, ownership, default ACLs, RLS state, and all policies."""
    if not session.in_transaction():
        raise RuntimeError("validate_publisher_role must execute inside an active transaction.")

    role_row = (
        await session.execute(
            text(
                "SELECT "
                "current_user, "
                "r.rolsuper, "
                "r.rolbypassrls, "
                "r.rolcreaterole, "
                "r.rolcreatedb, "
                "r.rolcanlogin, "
                "r.rolinherit, "
                "EXISTS ("
                "    SELECT 1 FROM pg_roles AS g "
                "    WHERE g.oid <> r.oid "
                "      AND pg_has_role(r.oid, g.oid, 'member')"
                ") AS has_any_role_membership, "
                "EXISTS ("
                "    SELECT 1 FROM pg_class AS c "
                "    JOIN pg_namespace AS n ON n.oid = c.relnamespace "
                "    WHERE n.nspname = 'public' "
                "      AND c.relname = ANY(:protected_tables) "
                "      AND pg_has_role(current_user, c.relowner, 'member')"
                ") AS owns_protected_table, "
                "EXISTS ("
                "    SELECT 1 FROM pg_namespace AS n "
                "    WHERE n.nspname NOT LIKE 'pg_%' "
                "      AND n.nspname <> 'information_schema' "
                "      AND pg_has_role(current_user, n.nspowner, 'member')"
                ") AS owns_app_schema, "
                "EXISTS ("
                "    SELECT 1 FROM pg_proc AS p "
                "    JOIN pg_namespace AS n ON n.oid = p.pronamespace "
                "    WHERE n.nspname = 'public' "
                "      AND p.proname = ANY(:publishing_fn_names) "
                "      AND pg_has_role(current_user, p.proowner, 'member')"
                ") AS owns_publishing_function, "
                "has_schema_privilege(current_user, 'public', 'USAGE') AS has_public_usage, "
                "EXISTS ("
                "    SELECT 1 FROM pg_namespace AS n "
                "    WHERE n.nspname NOT LIKE 'pg_%' "
                "      AND n.nspname <> 'information_schema' "
                "      AND has_schema_privilege(current_user, n.nspname, 'CREATE')"
                ") AS has_schema_create, "
                "has_schema_privilege('public', 'public', 'CREATE') AS public_has_schema_create, "
                "EXISTS ("
                "    SELECT 1 FROM pg_default_acl AS d, aclexplode(d.defaclacl) AS a "
                "    WHERE a.grantee IN (0::oid, r.oid)"
                ") AS has_default_acl_grants, "
                "EXISTS ("
                "    SELECT 1 FROM pg_class AS c "
                "    JOIN pg_namespace AS n ON n.oid = c.relnamespace "
                "    WHERE n.nspname NOT LIKE 'pg_%' "
                "      AND n.nspname <> 'information_schema' "
                "      AND c.relkind IN ('r', 'p', 'v', 'm', 'f') "
                "      AND NOT (n.nspname = 'public' AND c.relname = ANY(:protected_tables)) "
                "      AND has_table_privilege("
                "          current_user, "
                "          format('%I.%I', n.nspname, c.relname), "
                "          'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER'"
                "      )"
                ") AS has_unrelated_table_priv "
                "FROM pg_roles AS r "
                "WHERE r.rolname = current_user"
            ),
            {
                "protected_tables": list(_PROTECTED_TABLE_NAMES),
                "publishing_fn_names": list(_PUBLISHING_FUNCTION_NAMES),
            },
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
    _can_login = bool(role_row[5])
    can_inherit = bool(role_row[6])
    has_any_membership = bool(role_row[7])
    owns_protected_table = bool(role_row[8])
    owns_app_schema = bool(role_row[9])
    owns_publishing_fn = bool(role_row[10])
    has_public_usage = bool(role_row[11])
    has_schema_create = bool(role_row[12])
    public_has_schema_create = bool(role_row[13])
    has_default_acl = bool(role_row[14])
    has_unrelated_table_priv = bool(role_row[15])

    if role_name in {"anon", "authenticated", "service_role"} or has_any_membership:
        raise PublishCredentialError(
            f"Database role '{role_name}' has disallowed role membership for publishing."
        )
    if is_superuser or has_bypassrls or can_create_role or can_create_db or can_inherit:
        raise PublishCredentialError(
            f"Database role '{role_name}' has excessive attributes "
            "(SUPERUSER/BYPASSRLS/CREATEROLE/CREATEDB/INHERIT)."
        )
    if owns_protected_table or owns_app_schema or owns_publishing_fn:
        raise PublishCredentialError(
            f"Database role '{role_name}' owns protected tables, schemas, or publishing functions."
        )
    if not has_public_usage or has_schema_create or public_has_schema_create:
        raise PublishCredentialError(
            f"Database role '{role_name}' or PUBLIC has disallowed schema privileges."
        )
    if has_default_acl:
        raise PublishCredentialError(
            f"Database role '{role_name}' or PUBLIC has unexpected default ACL grants."
        )
    if has_unrelated_table_priv:
        raise PublishCredentialError(
            f"Database role '{role_name}' has unexpected privileges on "
            "unrelated application tables."
        )

    # Verify per-table effective privileges (publisher + PUBLIC) and RLS enabled state.
    table_priv_rows = (
        await session.execute(
            text(
                "SELECT "
                "c.relname, "
                "c.relrowsecurity, "
                "has_table_privilege(current_user, 'public.' || c.relname, 'SELECT'), "
                "has_table_privilege("
                "    current_user, 'public.' || c.relname, "
                "    'INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER'"
                ") OR has_any_column_privilege("
                "    current_user, 'public.' || c.relname, "
                "    'INSERT, UPDATE, REFERENCES'"
                "), "
                "has_table_privilege("
                "    'public', 'public.' || c.relname, "
                "    'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER'"
                ") OR has_any_column_privilege("
                "    'public', 'public.' || c.relname, "
                "    'SELECT, INSERT, UPDATE, REFERENCES'"
                ") "
                "FROM pg_class AS c "
                "JOIN pg_namespace AS n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relname = ANY(:protected_tables)"
            ),
            {"protected_tables": list(_PROTECTED_TABLE_NAMES)},
        )
    ).all()

    if len(table_priv_rows) != len(_PROTECTED_TABLE_NAMES):
        raise PublishCredentialError(
            "Unable to verify all protected tables and RLS metadata for editorial publishing."
        )

    for tbl_name, rls_enabled, can_sel, has_forbidden_priv, public_has_priv in table_priv_rows:
        if not bool(rls_enabled):
            raise PublishCredentialError(
                f"Protected table 'public.{tbl_name}' does not have ROW LEVEL SECURITY enabled."
            )
        if not bool(can_sel):
            raise PublishCredentialError(
                f"Database role '{role_name}' lacks required SELECT privilege on '{tbl_name}'."
            )
        if bool(has_forbidden_priv):
            raise PublishCredentialError(
                f"Database role '{role_name}' has forbidden direct write/DDL privileges "
                f"on '{tbl_name}'."
            )
        if bool(public_has_priv):
            raise PublishCredentialError(
                f"PUBLIC role has disallowed privileges on protected table '{tbl_name}'."
            )

    # Verify function EXECUTE privileges for publisher, PUBLIC, anon, and authenticated.
    pub_fn_checks = ", ".join(
        f"has_function_privilege(current_user, '{sig}', 'EXECUTE') AS p_exec_{i}, "
        f"has_function_privilege('public', '{sig}', 'EXECUTE') AS pub_exec_{i}, "
        f"has_function_privilege('anon', '{sig}', 'EXECUTE') AS anon_exec_{i}, "
        f"has_function_privilege('authenticated', '{sig}', 'EXECUTE') AS auth_exec_{i}"
        for i, sig in enumerate(_PUBLIC_PUBLISHING_FUNCTIONS)
    )
    int_fn_checks = ", ".join(
        f"has_function_privilege(current_user, '{sig}', 'EXECUTE') AS i_p_{i}, "
        f"has_function_privilege('public', '{sig}', 'EXECUTE') AS i_pub_{i}, "
        f"has_function_privilege('anon', '{sig}', 'EXECUTE') AS i_anon_{i}, "
        f"has_function_privilege('authenticated', '{sig}', 'EXECUTE') AS i_auth_{i}"
        for i, sig in enumerate(_INTERNAL_PUBLISHING_FUNCTIONS)
    )
    fn_row = (await session.execute(text(f"SELECT {pub_fn_checks}, {int_fn_checks}"))).one_or_none()
    if fn_row is None:
        raise PublishCredentialError(
            "Unable to verify publishing function EXECUTE privileges."
        )

    n_pub = len(_PUBLIC_PUBLISHING_FUNCTIONS)
    for i, sig in enumerate(_PUBLIC_PUBLISHING_FUNCTIONS):
        base = i * 4
        if not bool(fn_row[base]):
            raise PublishCredentialError(
                f"Database role '{role_name}' lacks EXECUTE privilege on '{sig}'."
            )
        if bool(fn_row[base + 1]) or bool(fn_row[base + 2]) or bool(fn_row[base + 3]):
            raise PublishCredentialError(
                f"PUBLIC, anon, or authenticated has disallowed EXECUTE privilege on '{sig}'."
            )

    int_base = n_pub * 4
    for i, sig in enumerate(_INTERNAL_PUBLISHING_FUNCTIONS):
        base = int_base + i * 4
        if (
            bool(fn_row[base])
            or bool(fn_row[base + 1])
            or bool(fn_row[base + 2])
            or bool(fn_row[base + 3])
        ):
            raise PublishCredentialError(
                f"Internal publishing helper '{sig}' has disallowed EXECUTE privilege."
            )

    # Inspect ALL policies on protected tables (including PUBLIC, anon, authenticated, restrictive).
    policy_rows = (
        await session.execute(
            text(
                "SELECT tablename, policyname, cmd, permissive, roles, qual, with_check "
                "FROM pg_policies "
                "WHERE schemaname = 'public' "
                "  AND tablename = ANY(:protected_tables)"
            ),
            {"protected_tables": list(_PROTECTED_TABLE_NAMES)},
        )
    ).all()

    expected_all = {**_EXPECTED_PUBLISHER_POLICIES, **_EXPECTED_PUBLIC_POLICIES}
    seen_policies: dict[tuple[str, str], str] = {}

    for tablename, policyname, cmd, permissive, roles, qual, with_check in policy_rows:
        tbl = str(tablename)
        pname = str(policyname)
        key = (tbl, pname)
        role_list = list(roles) if roles is not None else []

        if not role_list or "public" in role_list:
            raise PublishCredentialError(
                f"Disallowed PUBLIC-targeted RLS policy '{pname}' on '{tbl}'."
            )
        if str(permissive).upper() != "PERMISSIVE":
            raise PublishCredentialError(
                f"Unexpected RESTRICTIVE RLS policy '{pname}' on '{tbl}'."
            )
        if key in seen_policies:
            raise PublishCredentialError(f"Duplicate RLS policy '{pname}' on '{tbl}'.")

        expected_cmd = expected_all.get(key)
        if expected_cmd is None or str(cmd) != expected_cmd:
            raise PublishCredentialError(
                f"Unexpected or mismatched RLS policy '{pname}' ({cmd}) on '{tbl}'."
            )

        norm_qual = _normalize_pg_expr(qual)
        norm_check = _normalize_pg_expr(with_check)

        if key in _EXPECTED_PUBLISHER_POLICIES:
            if role_list != [role_name]:
                raise PublishCredentialError(
                    f"RLS policy '{pname}' on '{tbl}' must target only '{role_name}'."
                )
            if norm_qual != "true" or norm_check is not None:
                raise PublishCredentialError(
                    f"RLS SELECT policy '{pname}' on '{tbl}' has unexpected expression."
                )
        else:
            if set(role_list) != {"anon", "authenticated"} or len(role_list) != 2:
                raise PublishCredentialError(
                    f"Public RLS policy '{pname}' on '{tbl}' must target only anon, authenticated."
                )
            if norm_check is not None or not norm_qual or norm_qual == "true":
                raise PublishCredentialError(
                    f"Public RLS policy '{pname}' on '{tbl}' has weakened or invalid expression."
                )
            if "is_published = true" not in norm_qual:
                raise PublishCredentialError(
                    f"Public RLS policy '{pname}' on '{tbl}' must enforce is_published = true."
                )
            if tbl in _SCRIPT_TABLES and "review_status = 'approved'" not in norm_qual:
                raise PublishCredentialError(
                    f"Public RLS policy '{pname}' on '{tbl}' must enforce approved review_status."
                )

        seen_policies[key] = str(cmd)

    if set(seen_policies.keys()) != set(expected_all.keys()):
        missing = sorted(
            f"{t}.{p}" for (t, p) in set(expected_all.keys()) - set(seen_policies.keys())
        )
        raise PublishCredentialError(
            f"Missing required RLS policies on protected tables: {', '.join(missing)}."
        )

    return role_name
