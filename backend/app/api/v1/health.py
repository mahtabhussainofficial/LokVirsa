from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.core.config import Settings, get_settings
from app.core.health import HealthStatus, get_health_status
from app.core.responses import ApiResponse, ResponseMeta

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=ApiResponse[HealthStatus],
    status_code=status.HTTP_200_OK,
    summary="Health check",
)
def health_check(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiResponse[HealthStatus]:
    """Return service health status."""
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=get_health_status(settings),
        meta=ResponseMeta(request_id=request_id),
    )
