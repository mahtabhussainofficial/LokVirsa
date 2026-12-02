from typing import Any

from pydantic import BaseModel, Field


class AuthenticatedUser(BaseModel):
    """Authenticated user context extracted from verified Supabase JWT claims."""

    id: str
    email: str | None = None
    role: str | None = None
    aal: str | None = None
    session_id: str | None = None
    app_metadata: dict[str, Any] = Field(default_factory=dict)
    user_metadata: dict[str, Any] = Field(default_factory=dict)
