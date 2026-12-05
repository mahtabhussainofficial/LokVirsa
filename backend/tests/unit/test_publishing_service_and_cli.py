from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from app.core.config import Settings
from app.modules.learning.models import ReviewStatus
from app.modules.learning.publishing.cli import build_parser, main
from app.modules.learning.publishing.credentials import (
    _EXPECTED_PUBLIC_POLICIES,
    _EXPECTED_PUBLISHER_POLICIES,
    _INTERNAL_PUBLISHING_FUNCTIONS,
    _PROTECTED_TABLE_NAMES,
    _PUBLIC_PUBLISHING_FUNCTIONS,
    _SCRIPT_TABLES,
    PublishCredentialError,
    create_publish_engine,
    validate_publisher_role,
)
from app.modules.learning.publishing.service import (
    InvalidReviewTransitionError,
    PublishValidationError,
    UnpublishBlockedError,
    publish_parent,
    publish_script,
    transition_script_review,
    unpublish_parent,
    unpublish_script,
)
from app.modules.profiles.models import PunjabiScript
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

LESSON_ID = UUID("550e8400-e29b-41d4-a716-446655440501")


def _valid_role_row(
    role_name: str = "lokvirsa_publisher",
    *,
    rolsuper: bool = False,
    rolbypassrls: bool = False,
    rolcreaterole: bool = False,
    rolcreatedb: bool = False,
    rolcanlogin: bool = True,
    rolinherit: bool = False,
    has_any_membership: bool = False,
    owns_protected_table: bool = False,
    owns_app_schema: bool = False,
    owns_publishing_fn: bool = False,
    has_public_usage: bool = True,
    has_schema_create: bool = False,
    public_has_schema_create: bool = False,
    has_default_acl: bool = False,
    has_unrelated_table_priv: bool = False,
) -> tuple[object, ...]:
    return (
        role_name,
        rolsuper,
        rolbypassrls,
        rolcreaterole,
        rolcreatedb,
        rolcanlogin,
        rolinherit,
        has_any_membership,
        owns_protected_table,
        owns_app_schema,
        owns_publishing_fn,
        has_public_usage,
        has_schema_create,
        public_has_schema_create,
        has_default_acl,
        has_unrelated_table_priv,
    )


def _valid_table_priv_rows() -> list[tuple[object, ...]]:
    return [(tbl, True, True, False, False) for tbl in _PROTECTED_TABLE_NAMES]


def _valid_fn_row() -> tuple[bool, ...]:
    pub = []
    for _ in _PUBLIC_PUBLISHING_FUNCTIONS:
        pub.extend([True, False, False, False])
    internal = []
    for _ in _INTERNAL_PUBLISHING_FUNCTIONS:
        internal.extend([False, False, False, False])
    return tuple(pub + internal)


def _valid_policy_rows(role_name: str = "lokvirsa_publisher") -> list[tuple[object, ...]]:
    rows: list[tuple[object, ...]] = []
    for (tbl, pname), cmd in _EXPECTED_PUBLISHER_POLICIES.items():
        rows.append((tbl, pname, cmd, "PERMISSIVE", [role_name], "true", None))
    for (tbl, pname), cmd in _EXPECTED_PUBLIC_POLICIES.items():
        qual = (
            "(is_published = true AND review_status = 'approved'::review_status)"
            if tbl in _SCRIPT_TABLES
            else "(is_published = true)"
        )
        rows.append((tbl, pname, cmd, "PERMISSIVE", ["anon", "authenticated"], qual, None))
    return rows


def _mock_validation_session(
    *,
    role_row: tuple[object, ...] | None = None,
    table_rows: list[tuple[object, ...]] | None = None,
    fn_row: tuple[bool, ...] | None = None,
    policy_rows: list[tuple[object, ...]] | None = None,
) -> AsyncMock:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    r_res = MagicMock()
    r_res.one_or_none.return_value = role_row
    t_res = MagicMock()
    t_res.all.return_value = _valid_table_priv_rows() if table_rows is None else table_rows
    f_res = MagicMock()
    f_res.one_or_none.return_value = _valid_fn_row() if fn_row is None else fn_row
    p_res = MagicMock()
    p_res.all.return_value = _valid_policy_rows() if policy_rows is None else policy_rows

    session.execute.side_effect = [r_res, t_res, f_res, p_res]
    return session


def test_create_publish_engine_never_falls_back_to_runtime_database_url() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://app_user:secret@localhost:5432/lokvirsa",
        publish_database_url=None,
    )
    with pytest.raises(PublishCredentialError, match="PUBLISH_DATABASE_URL"):
        create_publish_engine(settings)

    pub_settings = Settings(
        database_url="postgresql+asyncpg://app_user:secret@localhost:5432/lokvirsa",
        publish_database_url=(
            "postgresql+asyncpg://lokvirsa_publisher:pubsecret@localhost:5432/lokvirsa"
        ),
    )
    engine = create_publish_engine(pub_settings)
    assert engine.url.username == "lokvirsa_publisher"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("role_row", "expected_msg"),
    [
        (_valid_role_row("anon", has_any_membership=True), "disallowed role membership"),
        (_valid_role_row("authenticated", has_any_membership=True), "disallowed role membership"),
        (
            _valid_role_row("lokvirsa_publisher", has_any_membership=True),
            "disallowed role membership",
        ),
        (_valid_role_row("postgres", rolsuper=True), "excessive attributes"),
        (_valid_role_row("bypass_role", rolbypassrls=True), "excessive attributes"),
        (_valid_role_row("role_creator", rolcreaterole=True), "excessive attributes"),
        (_valid_role_row("db_creator", rolcreatedb=True), "excessive attributes"),
        (_valid_role_row("inheriting_role", rolinherit=True), "excessive attributes"),
        (_valid_role_row("table_owner", owns_protected_table=True), "owns protected tables"),
        (_valid_role_row("schema_owner", owns_app_schema=True), "owns protected tables, schemas"),
        (_valid_role_row("fn_owner", owns_publishing_fn=True), "publishing functions"),
        (_valid_role_row("no_usage", has_public_usage=False), "disallowed schema privileges"),
        (_valid_role_row("schema_creator", has_schema_create=True), "disallowed schema privileges"),
        (
            _valid_role_row("pub_creator", public_has_schema_create=True),
            "disallowed schema privileges",
        ),
        (_valid_role_row("defacl_role", has_default_acl=True), "default ACL grants"),
        (
            _valid_role_row("profile_reader", has_unrelated_table_priv=True),
            "unrelated application tables",
        ),
    ],
)
async def test_validate_publisher_role_rejects_unsafe_role_attributes_and_memberships(
    role_row: tuple[object, ...],
    expected_msg: str,
) -> None:
    session = _mock_validation_session(role_row=role_row)
    with pytest.raises(PublishCredentialError, match=expected_msg):
        await validate_publisher_role(session)


@pytest.mark.anyio
async def test_validate_publisher_role_rejects_table_public_and_function_privilege_violations() -> (
    None
):
    # Disabled RLS on a protected table
    bad_rls = _valid_table_priv_rows()
    bad_rls[0] = (bad_rls[0][0], False, True, False, False)
    with pytest.raises(PublishCredentialError, match="ROW LEVEL SECURITY enabled"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), table_rows=bad_rls)
        )

    # Direct UPDATE/INSERT/DELETE on protected table
    direct_write = _valid_table_priv_rows()
    direct_write[2] = (direct_write[2][0], True, True, True, False)
    with pytest.raises(PublishCredentialError, match="forbidden direct write/DDL privileges"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), table_rows=direct_write)
        )

    # PUBLIC privilege on protected table
    public_priv = _valid_table_priv_rows()
    public_priv[-1] = (public_priv[-1][0], True, True, False, True)
    with pytest.raises(PublishCredentialError, match="PUBLIC role has disallowed privileges"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), table_rows=public_priv)
        )

    # Missing EXECUTE on public publishing function
    missing_exec = list(_valid_fn_row())
    missing_exec[0] = False
    with pytest.raises(PublishCredentialError, match="lacks EXECUTE privilege"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), fn_row=tuple(missing_exec))
        )

    # anon has EXECUTE on public publishing function
    anon_exec = list(_valid_fn_row())
    anon_exec[2] = True
    with pytest.raises(PublishCredentialError, match="PUBLIC, anon, or authenticated"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), fn_row=tuple(anon_exec))
        )

    # Publisher has EXECUTE on internal helper function
    internal_exec = list(_valid_fn_row())
    internal_exec[len(_PUBLIC_PUBLISHING_FUNCTIONS) * 4] = True
    with pytest.raises(PublishCredentialError, match="Internal publishing helper"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), fn_row=tuple(internal_exec))
        )


@pytest.mark.anyio
async def test_validate_publisher_role_rejects_public_restrictive_and_weakened_policies() -> None:
    # Missing a policy
    with pytest.raises(PublishCredentialError, match="Missing required RLS policies"):
        await validate_publisher_role(
            _mock_validation_session(
                role_row=_valid_role_row(), policy_rows=_valid_policy_rows()[:-1]
            )
        )

    # PUBLIC-targeted policy
    pub_pol = [
        *_valid_policy_rows(),
        ("lessons", "lessons_public_all", "SELECT", "PERMISSIVE", ["public"], "true", None),
    ]
    with pytest.raises(PublishCredentialError, match="Disallowed PUBLIC-targeted RLS policy"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), policy_rows=pub_pol)
        )

    # Unexpected RESTRICTIVE policy
    restr_pol = [
        *_valid_policy_rows(),
        (
            "lessons",
            "lessons_restrictive",
            "SELECT",
            "RESTRICTIVE",
            ["lokvirsa_publisher"],
            "true",
            None,
        ),
    ]
    with pytest.raises(PublishCredentialError, match="Unexpected RESTRICTIVE RLS policy"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), policy_rows=restr_pol)
        )

    # Unexpected extra FOR ALL policy
    extra_all = [
        *_valid_policy_rows(),
        ("lessons", "lessons_all", "ALL", "PERMISSIVE", ["lokvirsa_publisher"], "true", "true"),
    ]
    with pytest.raises(PublishCredentialError, match="Unexpected or mismatched RLS policy"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), policy_rows=extra_all)
        )

    # Weakened public-read policy (USING true)
    weak_pub = _valid_policy_rows()
    idx = next(i for i, r in enumerate(weak_pub) if r[1] == "lesson_scripts_select_published")
    tbl, pname, cmd, perm, roles, _q, wc = weak_pub[idx]
    weak_pub[idx] = (tbl, pname, cmd, perm, roles, "true", wc)
    with pytest.raises(PublishCredentialError, match="weakened or invalid expression"):
        await validate_publisher_role(
            _mock_validation_session(role_row=_valid_role_row(), policy_rows=weak_pub)
        )


@pytest.mark.anyio
async def test_validate_publisher_role_fails_closed_when_role_metadata_missing() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True
    res = MagicMock()
    res.one_or_none.return_value = None
    session.execute.return_value = res

    with pytest.raises(PublishCredentialError, match="Unable to verify database role metadata"):
        await validate_publisher_role(session)


@pytest.mark.anyio
async def test_validate_publisher_role_accepts_editorial_role() -> None:
    session = _mock_validation_session(role_row=_valid_role_row())
    role = await validate_publisher_role(session)
    assert role == "lokvirsa_publisher"
    role_query_sql = str(session.execute.call_args_list[0].args[0].text)
    assert "has_table_privilege(          current_user,           c.oid," in role_query_sql
    assert "format('%I.%I', n.nspname, c.relname)" not in role_query_sql


@pytest.mark.anyio
async def test_publishing_service_delegates_to_db_routines_and_maps_errors() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    res = MagicMock()
    res.all.return_value = [
        ("lesson_script", LESSON_ID, "shahmukhi", "is_published", "False", "True", "Publish")
    ]
    session.execute.return_value = res

    changes = await publish_script(
        session,
        entity_type="lesson",
        entity_id=LESSON_ID,
        script=PunjabiScript.SHAHMUKHI,
        actor="  operator-1  ",
    )
    assert len(changes) == 1
    assert changes[0].new_value is True
    assert changes[0].script == PunjabiScript.SHAHMUKHI
    stmt, params = session.execute.call_args.args
    assert "public.editorial_publish_script" in str(stmt)
    assert params["actor"] == "operator-1"

    for prefix, exc_cls, fn in (
        (
            "INVALID_REVIEW_TRANSITION: bad transition",
            InvalidReviewTransitionError,
            lambda: transition_script_review(
                session,
                entity_type="lesson",
                entity_id=LESSON_ID,
                script=PunjabiScript.SHAHMUKHI,
                to_status=ReviewStatus.APPROVED,
                reviewer="linguist-1",
            ),
        ),
        (
            "PUBLISH_VALIDATION: missing dependency",
            PublishValidationError,
            lambda: publish_parent(
                session,
                entity_type="lesson",
                entity_id=LESSON_ID,
                actor="operator-1",
            ),
        ),
        (
            "UNPUBLISH_BLOCKED: blocked by dependents",
            UnpublishBlockedError,
            lambda: unpublish_parent(
                session,
                entity_type="lesson",
                entity_id=LESSON_ID,
                actor="operator-1",
            ),
        ),
    ):
        session.execute.side_effect = DBAPIError("SELECT 1", {}, Exception(prefix))
        with pytest.raises(exc_cls):
            await fn()


@pytest.mark.anyio
@pytest.mark.parametrize("bad_actor", [None, "", "   "])
async def test_publishing_operations_reject_missing_or_blank_actor_before_db_writes(
    bad_actor: str | None,
) -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    with pytest.raises(PublishValidationError, match="Reviewer identity must be non-empty"):
        await transition_script_review(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=PunjabiScript.SHAHMUKHI,
            to_status=ReviewStatus.IN_REVIEW,
            reviewer=bad_actor,  # type: ignore[arg-type]
        )
    with pytest.raises(PublishValidationError, match="Actor identity must be non-empty"):
        await publish_script(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=PunjabiScript.SHAHMUKHI,
            actor=bad_actor,  # type: ignore[arg-type]
        )
    with pytest.raises(PublishValidationError, match="Actor identity must be non-empty"):
        await publish_parent(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            actor=bad_actor,  # type: ignore[arg-type]
        )
    with pytest.raises(PublishValidationError, match="Actor identity must be non-empty"):
        await unpublish_script(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=PunjabiScript.SHAHMUKHI,
            actor=bad_actor,  # type: ignore[arg-type]
        )
    with pytest.raises(PublishValidationError, match="Actor identity must be non-empty"):
        await unpublish_parent(
            session,
            entity_type="lesson",
            entity_id=LESSON_ID,
            actor=bad_actor,  # type: ignore[arg-type]
        )

    session.execute.assert_not_awaited()


def test_public_learning_routes_remain_read_only_and_isolated_from_publishing() -> None:
    from app.modules.learning.router import router as learning_router

    assert learning_router.routes
    for route in learning_router.routes:
        methods = getattr(route, "methods", set())
        assert methods <= {"GET", "HEAD", "OPTIONS"}


def test_publishing_cli_requires_actor_handles_validation_and_db_errors(
    capsys: pytest.CaptureFixture[str],
) -> None:
    parser = build_parser()
    for missing_actor_argv in (
        [
            "publish-script",
            "--entity-type",
            "lesson",
            "--entity-id",
            str(LESSON_ID),
            "--script",
            "shahmukhi",
            "--dry-run",
        ],
        ["publish", "--entity-type", "lesson", "--entity-id", str(LESSON_ID), "--dry-run"],
        [
            "unpublish-script",
            "--entity-type",
            "lesson",
            "--entity-id",
            str(LESSON_ID),
            "--script",
            "shahmukhi",
            "--dry-run",
        ],
        ["unpublish", "--entity-type", "lesson", "--entity-id", str(LESSON_ID), "--dry-run"],
        [
            "unpublish",
            "--entity-type",
            "lesson",
            "--entity-id",
            str(LESSON_ID),
            "--actor",
            "operator-1",
            "--force",
            "--dry-run",
        ],
    ):
        with pytest.raises(SystemExit):
            parser.parse_args(missing_actor_argv)

    tx = AsyncMock()
    tx.is_active = True
    session = AsyncMock(spec=AsyncSession)
    session.begin = AsyncMock(return_value=tx)

    session_cm = AsyncMock()
    session_cm.__aenter__.return_value = session
    session_cm.__aexit__.return_value = False
    factory = MagicMock(return_value=session_cm)
    engine = SimpleNamespace(dispose=AsyncMock())

    fake_change = [
        SimpleNamespace(
            entity_type="lesson",
            entity_id=LESSON_ID,
            script=None,
            field="is_published",
            old_value=False,
            new_value=True,
            reason="Publish lesson",
        )
    ]

    with (
        patch("app.modules.learning.publishing.cli.get_settings", return_value=Settings()),
        patch("app.modules.learning.publishing.cli.create_publish_engine", return_value=engine),
        patch("app.modules.learning.publishing.cli.create_session_factory", return_value=factory),
        patch(
            "app.modules.learning.publishing.cli.validate_publisher_role",
            new=AsyncMock(return_value="lokvirsa_publisher"),
        ),
        patch(
            "app.modules.learning.publishing.cli.publish_parent",
            new=AsyncMock(return_value=fake_change),
        ),
    ):
        code = main(
            [
                "publish",
                "--entity-type",
                "lesson",
                "--entity-id",
                str(LESSON_ID),
                "--actor",
                "operator-1",
                "--dry-run",
            ]
        )

    assert code == 0
    tx.rollback.assert_awaited_once()
    tx.commit.assert_not_awaited()
    out = capsys.readouterr().out
    assert "DRY-RUN: 1 change(s):" in out

    tx.reset_mock()
    with (
        patch("app.modules.learning.publishing.cli.get_settings", return_value=Settings()),
        patch("app.modules.learning.publishing.cli.create_publish_engine", return_value=engine),
        patch("app.modules.learning.publishing.cli.create_session_factory", return_value=factory),
        patch(
            "app.modules.learning.publishing.cli.validate_publisher_role",
            new=AsyncMock(
                side_effect=OperationalError(
                    "SELECT 1", {}, Exception("postgresql+asyncpg://user:supersecret@10.0.0.5/db")
                )
            ),
        ),
    ):
        err_code = main(
            [
                "publish",
                "--entity-type",
                "lesson",
                "--entity-id",
                str(LESSON_ID),
                "--actor",
                "operator-1",
                "--apply",
            ]
        )

    assert err_code == 1
    tx.rollback.assert_awaited_once()
    tx.commit.assert_not_awaited()
    err_out = capsys.readouterr().err
    assert "Database error (OperationalError)" in err_out
    assert "supersecret" not in err_out
    assert "10.0.0.5" not in err_out

    with patch(
        "app.modules.learning.publishing.cli.get_settings",
        side_effect=lambda: Settings(publish_database_url="postgres://secret:pw@host/db"),
    ):
        cfg_code = main(
            [
                "publish",
                "--entity-type",
                "lesson",
                "--entity-id",
                str(LESSON_ID),
                "--actor",
                "operator-1",
                "--dry-run",
            ]
        )
    assert cfg_code == 1
    cfg_err = capsys.readouterr().err
    assert "Configuration error (ValidationError)" in cfg_err
    assert "secret" not in cfg_err
    assert "pw@host" not in cfg_err
