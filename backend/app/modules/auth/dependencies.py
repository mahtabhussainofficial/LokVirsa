from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, AuthenticationError
from app.core.security import JWKSClient, verify_supabase_jwt
from app.db.session import apply_rls_context, get_db_session
from app.modules.auth.schemas import AuthenticatedUser
from app.modules.auth.service import build_authenticated_user

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedUser:
    """Validate Bearer JWT using Supabase JWKS and return the authenticated user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication credentials were not provided.")

    token = credentials.credentials.strip()
    if not token:
        raise AuthenticationError("Authentication credentials were not provided.")

    jwks_client: JWKSClient | None = getattr(request.app.state, "jwks_client", None)
    issuer = settings.resolved_supabase_jwt_issuer
    if jwks_client is None or issuer is None:
        raise AppError(
            code="SERVICE_UNAVAILABLE",
            message="Authentication service is not configured.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    claims = await verify_supabase_jwt(
        token,
        jwks_client=jwks_client,
        issuer=issuer,
        audience=settings.supabase_jwt_audience,
    )
    return build_authenticated_user(claims)


async def get_authenticated_db_session(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AsyncIterator[AsyncSession]:
    """Yield a transaction-scoped AsyncSession with verified user RLS context.

    Identity is derived exclusively from `get_current_user` (verified JWT)
    and never from client-supplied request parameters.
    """
    async with session.begin():
        await apply_rls_context(
            session,
            user_id=current_user.id,
            role=current_user.role or "authenticated",
        )
        yield session
