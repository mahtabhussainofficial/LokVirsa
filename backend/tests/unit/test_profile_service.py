from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from app.core.exceptions import AppError
from app.modules.auth.schemas import AuthenticatedUser
from app.modules.profiles.models import Profile, PunjabiScript
from app.modules.profiles.repository import create_profile_if_absent
from app.modules.profiles.schemas import ProfileUpdateRequest
from app.modules.profiles.service import (
    derive_default_display_name,
    get_my_profile,
    update_my_profile,
)
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession


def _make_user(
    user_id: str = "550e8400-e29b-41d4-a716-446655440000",
    email: str | None = "heer@lokvirsa.example",
    user_metadata: dict[str, object] | None = None,
) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=user_id,
        email=email,
        role="authenticated",
        user_metadata=user_metadata or {},
    )


def _make_profile(user_id: str = "550e8400-e29b-41d4-a716-446655440000") -> Profile:
    now = datetime.now(UTC)
    return Profile(
        id=UUID(user_id),
        display_name="Heer",
        avatar_url="https://cdn.example/avatar.png",
        preferred_script=PunjabiScript.SHAHMUKHI,
        created_at=now,
        updated_at=now,
    )


def test_profile_update_request_validation() -> None:
    valid = ProfileUpdateRequest(
        display_name="  Waris Shah  ",
        avatar_url="https://cdn.example/waris.png",
        preferred_script=PunjabiScript.GURMUKHI,
    )
    assert valid.display_name == "Waris Shah"
    assert valid.preferred_script == PunjabiScript.GURMUKHI

    clear_avatar = ProfileUpdateRequest(avatar_url=None)
    assert clear_avatar.model_dump(exclude_unset=True) == {"avatar_url": None}

    with pytest.raises(ValidationError):
        ProfileUpdateRequest()

    with pytest.raises(ValidationError):
        ProfileUpdateRequest(display_name="   ")

    with pytest.raises(ValidationError):
        ProfileUpdateRequest(display_name=None)

    with pytest.raises(ValidationError):
        ProfileUpdateRequest(preferred_script=None)

    with pytest.raises(ValidationError):
        ProfileUpdateRequest(avatar_url="javascript:alert(1)")

    with pytest.raises(ValidationError):
        ProfileUpdateRequest.model_validate({"display_name": "Test", "id": "other-id"})


def test_derive_default_display_name() -> None:
    user_with_name = _make_user(user_metadata={"full_name": " Bulleh Shah "})
    assert derive_default_display_name(user_with_name) == "Bulleh Shah"
    assert derive_default_display_name(_make_user(email="shiv@lokvirsa.example")) == "shiv"
    assert derive_default_display_name(_make_user(email=None)) == "LokVirsa Learner"


@pytest.mark.anyio
async def test_get_my_profile_returns_profile_or_raises_404() -> None:
    session = AsyncMock(spec=AsyncSession)
    user = _make_user()
    expected = _make_profile()

    with patch(
        "app.modules.profiles.service.get_profile_by_id",
        new=AsyncMock(return_value=expected),
    ):
        profile = await get_my_profile(session, user)
        assert profile is expected

    with (
        patch("app.modules.profiles.service.get_profile_by_id", new=AsyncMock(return_value=None)),
        pytest.raises(AppError) as exc_info,
    ):
        await get_my_profile(session, user)

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "PROFILE_NOT_FOUND"


@pytest.mark.anyio
async def test_update_my_profile_lazy_creates_when_missing() -> None:
    session = AsyncMock(spec=AsyncSession)
    user = _make_user()
    created = _make_profile()
    payload = ProfileUpdateRequest(preferred_script=PunjabiScript.ROMAN)

    with (
        patch("app.modules.profiles.service.get_profile_by_id", new=AsyncMock(return_value=None)),
        patch(
            "app.modules.profiles.service.create_profile_if_absent",
            new=AsyncMock(return_value=created),
        ) as mock_create,
        patch(
            "app.modules.profiles.service.update_profile_fields",
            new=AsyncMock(return_value=created),
        ) as mock_update,
    ):
        result = await update_my_profile(session, user, payload)

    assert result is created
    mock_create.assert_awaited_once()
    mock_update.assert_awaited_once_with(
        session,
        created,
        updates={"preferred_script": PunjabiScript.ROMAN},
    )


@pytest.mark.anyio
async def test_create_profile_if_absent_uses_on_conflict_do_nothing() -> None:
    session = AsyncMock(spec=AsyncSession)
    expected = _make_profile()
    scalar_result = MagicMock()
    scalar_result.scalar_one_or_none.return_value = expected
    session.execute.side_effect = [MagicMock(), scalar_result]

    profile = await create_profile_if_absent(
        session,
        user_id=UUID("550e8400-e29b-41d4-a716-446655440000"),
        display_name="Heer",
    )

    assert profile is expected
    assert session.execute.await_count == 2
    insert_sql = str(session.execute.await_args_list[0].args[0])
    assert "ON CONFLICT (id) DO NOTHING" in insert_sql
