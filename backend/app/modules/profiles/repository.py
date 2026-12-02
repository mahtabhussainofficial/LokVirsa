from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.profiles.models import Profile, PunjabiScript


async def get_profile_by_id(session: AsyncSession, user_id: UUID) -> Profile | None:
    """Fetch a single profile by user UUID under the active RLS session."""
    result = await session.execute(select(Profile).where(Profile.id == user_id))
    return result.scalar_one_or_none()


async def create_profile_if_absent(
    session: AsyncSession,
    *,
    user_id: UUID,
    display_name: str,
    avatar_url: str | None = None,
    preferred_script: PunjabiScript = PunjabiScript.SHAHMUKHI,
) -> Profile:
    """Concurrently safe lazy profile creation using PostgreSQL ON CONFLICT DO NOTHING."""
    stmt = (
        pg_insert(Profile)
        .values(
            id=user_id,
            display_name=display_name,
            avatar_url=avatar_url,
            preferred_script=preferred_script,
        )
        .on_conflict_do_nothing(index_elements=[Profile.id])
    )
    await session.execute(stmt)
    profile = await get_profile_by_id(session, user_id)
    if profile is None:
        raise RuntimeError("Profile could not be loaded after upsert.")
    return profile


async def update_profile_fields(
    session: AsyncSession,
    profile: Profile,
    *,
    updates: dict[str, Any],
) -> Profile:
    """Apply validated field updates to an existing Profile and refresh state."""
    for field, value in updates.items():
        setattr(profile, field, value)
    await session.flush()
    await session.refresh(profile)
    return profile
