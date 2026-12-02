from typing import Any

from app.modules.auth.schemas import AuthenticatedUser


def build_authenticated_user(claims: dict[str, Any]) -> AuthenticatedUser:
    """Map verified Supabase JWT claims into an AuthenticatedUser model."""
    raw_app_metadata = claims.get("app_metadata")
    raw_user_metadata = claims.get("user_metadata")

    return AuthenticatedUser(
        id=str(claims["sub"]),
        email=claims.get("email") if isinstance(claims.get("email"), str) else None,
        role=claims.get("role") if isinstance(claims.get("role"), str) else None,
        aal=claims.get("aal") if isinstance(claims.get("aal"), str) else None,
        session_id=(
            claims.get("session_id") if isinstance(claims.get("session_id"), str) else None
        ),
        app_metadata=raw_app_metadata if isinstance(raw_app_metadata, dict) else {},
        user_metadata=raw_user_metadata if isinstance(raw_user_metadata, dict) else {},
    )
