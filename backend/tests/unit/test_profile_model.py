import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.db.session import apply_rls_context
from app.modules.auth.dependencies import get_authenticated_db_session
from app.modules.auth.schemas import AuthenticatedUser
from app.modules.profiles.models import Profile, PunjabiScript
from sqlalchemy.ext.asyncio import AsyncSession


def test_profile_model_schema_constraints_and_relationships() -> None:
    table = Profile.__table__
    assert table.schema == "public"
    assert table.name == "profiles"

    column_names = set(table.columns.keys())
    assert column_names == {
        "id",
        "display_name",
        "avatar_url",
        "preferred_script",
        "created_at",
        "updated_at",
    }
    # Ensure no auth/credential duplication.
    assert not (column_names & {"password", "password_hash", "jwt", "access_token", "email"})

    id_col = table.c.id
    assert id_col.primary_key is True
    fks = list(id_col.foreign_keys)
    assert len(fks) == 1
    assert fks[0].target_fullname == "auth.users.id"
    assert fks[0].ondelete == "CASCADE"

    assert table.c.display_name.nullable is False
    assert table.c.avatar_url.nullable is True
    assert table.c.preferred_script.nullable is False
    assert str(table.c.created_at.server_default.arg) == "CURRENT_TIMESTAMP"
    assert str(table.c.updated_at.server_default.arg) == "CURRENT_TIMESTAMP"
    assert [member.value for member in PunjabiScript] == ["shahmukhi", "gurmukhi", "roman"]

    constraint_names = {c.name for c in table.constraints if c.name}
    assert "ck_profiles_display_name_not_blank" in constraint_names
    assert "ck_profiles_avatar_url_http" in constraint_names

    index_names = {idx.name for idx in table.indexes}
    assert "ix_profiles_preferred_script" in index_names


@pytest.mark.anyio
async def test_apply_rls_context_sets_role_and_claims_from_verified_user() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True

    await apply_rls_context(
        session,
        user_id="550e8400-e29b-41d4-a716-446655440000",
        role="authenticated",
    )

    assert session.execute.await_count == 2
    first_call_sql = str(session.execute.await_args_list[0].args[0])
    second_call_sql = str(session.execute.await_args_list[1].args[0])
    second_call_params = session.execute.await_args_list[1].args[1]

    assert first_call_sql == "SET LOCAL ROLE authenticated"
    assert "set_config('request.jwt.claims', :claims, true)" in second_call_sql
    assert json.loads(second_call_params["claims"]) == {
        "sub": "550e8400-e29b-41d4-a716-446655440000",
        "role": "authenticated",
    }


@pytest.mark.anyio
async def test_apply_rls_context_requires_active_transaction_and_valid_uuid() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = False

    with pytest.raises(RuntimeError, match="active transaction"):
        await apply_rls_context(
            session,
            user_id="550e8400-e29b-41d4-a716-446655440000",
        )

    session.in_transaction.return_value = True
    with pytest.raises(ValueError):
        await apply_rls_context(session, user_id="not-a-uuid")

    with pytest.raises(ValueError, match="authenticated"):
        await apply_rls_context(
            session,
            user_id="550e8400-e29b-41d4-a716-446655440000",
            role="service_role",
        )


@pytest.mark.anyio
async def test_get_authenticated_db_session_applies_rls_inside_transaction() -> None:
    tx_cm = AsyncMock()
    tx_cm.__aenter__.return_value = None
    tx_cm.__aexit__.return_value = False

    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = True
    session.begin = MagicMock(return_value=tx_cm)

    user = AuthenticatedUser(
        id="550e8400-e29b-41d4-a716-446655440000",
        role="authenticated",
    )

    gen = get_authenticated_db_session(current_user=user, session=session)
    yielded = await gen.__anext__()
    assert yielded is session
    session.begin.assert_called_once()
    assert session.execute.await_count == 2

    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()
