from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.auth.schemas import AuthenticatedUser
from app.modules.profiles.models import Profile, PunjabiScript
from app.modules.profiles.repository import (
    create_profile_if_absent,
    get_profile_by_id,
    update_profile_fields,
)
from app.modules.profiles.schemas import ProfileUpdateRequest


def derive_default_display_name(user: AuthenticatedUser) -> str:
    """Derive a safe non-blank display name fallback from verified JWT user context."""
    for key in ("full_name", "name", "display_name"):
        candidate = user.user_metadata.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()[:100]

    if user.email and "@" in user.email:
        local_part = user.email.split("@", maxsplit=1)[0].strip()
        if local_part:
            return local_part[:100]

    return "LokVirsa Learner"


async def get_my_profile(session: AsyncSession, user: AuthenticatedUser) -> Profile:
    """Return the authenticated user's profile or raise 404 when absent."""
    user_id = UUID(user.id)
    profile = await get_profile_by_id(session, user_id)
    if profile is None:
        raise AppError(
            code="PROFILE_NOT_FOUND",
            message="User profile not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return profile


async def update_my_profile(
    session: AsyncSession,
    user: AuthenticatedUser,
    payload: ProfileUpdateRequest,
) -> Profile:
    """Update the authenticated user's profile, creating it safely if absent."""
    user_id = UUID(user.id)
    updates = payload.model_dump(exclude_unset=True)

    profile = await get_profile_by_id(session, user_id)
    if profile is None:
        initial_name = updates.get("display_name") or derive_default_display_name(user)
        initial_avatar = updates.get("avatar_url")
        initial_script = updates.get("preferred_script") or PunjabiScript.SHAHMUKHI
        profile = await create_profile_if_absent(
            session,
            user_id=user_id,
            display_name=initial_name,
            avatar_url=initial_avatar,
            preferred_script=initial_script,
        )

    return await update_profile_fields(session, profile, updates=updates)
