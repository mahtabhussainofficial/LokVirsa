import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import build_internal_error_response, register_exception_handlers
from app.core.logging import configure_logging
from app.core.security import JWKSClient
from app.db.session import DatabaseManager

logger = logging.getLogger(__name__)

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _resolve_request_id(raw_value: str | None) -> str:
    """Accept safe client-provided request IDs or generate a fresh UUIDv4."""
    if raw_value and _REQUEST_ID_PATTERN.fullmatch(raw_value):
        return raw_value
    return str(uuid4())


class RequestIDMiddleware:
    """Pure ASGI middleware that ensures every HTTP request/response has an X-Request-ID."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        request_id = _resolve_request_id(headers.get("x-request-id"))
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Request-ID"] = request_id
            await send(message)

        await self.app(scope, receive, send_wrapper)


class UnhandledExceptionMiddleware:
    """Pure ASGI middleware converting unhandled exceptions inside CORS/RequestID boundaries."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            if response_started:
                raise
            logger.exception("Unhandled backend exception: %s", type(exc).__name__)
            response = build_internal_error_response()
            await response(scope, receive, send)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown resources."""
    settings = get_settings()
    if settings.database_url is not None:
        application.state.db = DatabaseManager(settings)
    else:
        application.state.db = None

    jwks_url = settings.resolved_supabase_jwks_url
    if jwks_url is not None:
        application.state.jwks_client = JWKSClient(
            jwks_url,
            cache_ttl_seconds=settings.supabase_jwks_cache_ttl_seconds,
            timeout_seconds=settings.supabase_jwks_timeout_seconds,
        )
    else:
        application.state.jwks_client = None

    try:
        yield
    finally:
        if application.state.jwks_client is not None:
            await application.state.jwks_client.aclose()
        if application.state.db is not None:
            await application.state.db.dispose()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings.app_env)

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
        openapi_url="/openapi.json" if settings.is_development else None,
        lifespan=lifespan,
    )

    # Registration is LIFO: UnhandledException -> CORS -> RequestID (outermost).
    # Unhandled 500s are converted before exiting CORSMiddleware and RequestIDMiddleware
    # so error responses always retain CORS headers and X-Request-ID.
    application.add_middleware(UnhandledExceptionMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    application.add_middleware(RequestIDMiddleware)

    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    return application


app = create_app()
