from pydantic import BaseModel

from app.core.config import Settings


class HealthStatus(BaseModel):
    """Service health status payload."""

    status: str
    service: str
    version: str | None = None
    environment: str | None = None


def get_health_status(settings: Settings) -> HealthStatus:
    """Build current application health status without coupling to route handlers."""
    include_metadata = settings.app_env in ("development", "test")
    return HealthStatus(
        status="ok",
        service=settings.app_name,
        version=settings.app_version if include_metadata else None,
        environment=settings.app_env if include_metadata else None,
    )
