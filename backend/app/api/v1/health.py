from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.health import HealthStatus, get_health_status
from app.core.responses import ApiResponse, ResponseMeta
from app.db.session import DatabaseManager, check_database_connectivity

router = APIRouter(tags=["health"])


class ReadinessStatus(BaseModel):
    """Service and database readiness payload."""

    status: str
    database: str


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


@router.get(
    "/health/ready",
    response_model=ApiResponse[ReadinessStatus],
    status_code=status.HTTP_200_OK,
    summary="Readiness check",
)
async def readiness_check(request: Request) -> ApiResponse[ReadinessStatus]:
    """Verify service readiness including PostgreSQL connectivity."""
    db_manager: DatabaseManager | None = getattr(request.app.state, "db", None)
    if db_manager is None:
        raise AppError(
            code="SERVICE_UNAVAILABLE",
            message="Database is not configured.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    is_connected = await check_database_connectivity(db_manager.engine)
    if not is_connected:
        raise AppError(
            code="SERVICE_UNAVAILABLE",
            message="Database connectivity check failed.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=ReadinessStatus(status="ok", database="ok"),
        meta=ResponseMeta(request_id=request_id),
    )
