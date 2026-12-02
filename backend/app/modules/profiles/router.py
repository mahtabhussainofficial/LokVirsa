from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.responses import ApiResponse, ResponseMeta
from app.modules.auth.dependencies import get_authenticated_db_session, get_current_user
from app.modules.auth.schemas import AuthenticatedUser
from app.modules.profiles.schemas import ProfileResponse, ProfileUpdateRequest
from app.modules.profiles.service import get_my_profile, update_my_profile

router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.get(
    "/me",
    response_model=ApiResponse[ProfileResponse],
    status_code=status.HTTP_200_OK,
    summary="Get current user's profile",
)
async def read_my_profile(
    request: Request,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db_session)],
) -> ApiResponse[ProfileResponse]:
    """Return the authenticated user's profile."""
    profile = await get_my_profile(session, current_user)
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=ProfileResponse.model_validate(profile),
        meta=ResponseMeta(request_id=request_id),
    )


@router.patch(
    "/me",
    response_model=ApiResponse[ProfileResponse],
    status_code=status.HTTP_200_OK,
    summary="Update current user's profile",
)
async def patch_my_profile(
    request: Request,
    payload: ProfileUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db_session)],
) -> ApiResponse[ProfileResponse]:
    """Update the authenticated user's own profile."""
    profile = await update_my_profile(session, current_user, payload)
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=ProfileResponse.model_validate(profile),
        meta=ResponseMeta(request_id=request_id),
    )
