from pydantic import BaseModel

from app.core.config import Settings


class HealthStatus(BaseModel):
    """Service health status payload."""

    status: str
    service: str
    version: str
    environment: str


def get_health_status(settings: Settings) -> HealthStatus:
    """Build current application health status without coupling to route handlers."""
    return HealthStatus(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )
