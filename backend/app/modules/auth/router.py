from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.core.responses import ApiResponse, ResponseMeta
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.schemas import AuthenticatedUser

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get(
    "/me",
    response_model=ApiResponse[AuthenticatedUser],
    status_code=status.HTTP_200_OK,
    summary="Current authenticated user",
)
async def read_current_user(
    request: Request,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> ApiResponse[AuthenticatedUser]:
    """Protected endpoint returning the verified JWT user context."""
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=current_user,
        meta=ResponseMeta(request_id=request_id),
    )
