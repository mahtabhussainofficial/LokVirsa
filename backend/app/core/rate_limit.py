import math
import time
from collections import deque

from fastapi import status
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.responses import ErrorBody, ErrorResponse


class InMemoryRateLimiter:
    """Bounded in-memory sliding-window rate limiter keyed by client IP and bucket.

    Note: This protects single-process deployments without external dependencies.
    Multi-replica production deployments should also enforce rate limits at the
    reverse proxy / edge WAF or use a shared store.
    """

    def __init__(
        self,
        *,
        max_requests: int,
        window_seconds: int,
        max_tracked_keys: int = 10_000,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_tracked_keys = max_tracked_keys
        self._buckets: dict[str, deque[float]] = {}

    def _evict_if_needed(self, now: float) -> None:
        if len(self._buckets) < self.max_tracked_keys:
            return

        cutoff = now - self.window_seconds
        stale_keys = [
            key
            for key, timestamps in self._buckets.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for key in stale_keys:
            del self._buckets[key]

        # If still at capacity, drop the oldest tracked key to keep memory bounded.
        if len(self._buckets) >= self.max_tracked_keys:
            oldest_key = next(iter(self._buckets))
            del self._buckets[oldest_key]

    def check(self, key: str) -> tuple[bool, int]:
        """Record a request for `key` if allowed, returning `(allowed, retry_after_seconds)`."""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        bucket = self._buckets.get(key)
        if bucket is None:
            self._evict_if_needed(now)
            bucket = deque()
            self._buckets[key] = bucket

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, math.ceil((bucket[0] + self.window_seconds) - now))
            return False, retry_after

        bucket.append(now)
        return True, 0


class RateLimitMiddleware:
    """Pure ASGI middleware enforcing per-IP rate limits with standard error envelopes."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        general_limiter: InMemoryRateLimiter,
        sensitive_limiter: InMemoryRateLimiter,
        api_prefix: str,
    ) -> None:
        self.app = app
        self.general_limiter = general_limiter
        self.sensitive_limiter = sensitive_limiter
        self.api_prefix = api_prefix
        self._liveness_path = f"{api_prefix}/health"
        self._sensitive_prefixes = (
            f"{api_prefix}/auth",
            f"{api_prefix}/profiles",
            f"{api_prefix}/health/ready",
        )

    def _is_sensitive_path(self, path: str) -> bool:
        return any(
            path == prefix or path.startswith(f"{prefix}/") for prefix in self._sensitive_prefixes
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        path = scope.get("path", "")
        if method == "OPTIONS" or path == self._liveness_path:
            await self.app(scope, receive, send)
            return

        # Use the direct socket peer rather than unverified X-Forwarded-For headers.
        client = scope.get("client")
        client_ip = client[0] if isinstance(client, tuple) and client else "unknown"

        if self._is_sensitive_path(path):
            allowed, retry_after = self.sensitive_limiter.check(f"sensitive:{client_ip}")
        else:
            allowed, retry_after = self.general_limiter.check(f"general:{client_ip}")

        if not allowed:
            payload = ErrorResponse(
                error=ErrorBody(
                    code="TOO_MANY_REQUESTS",
                    message="Rate limit exceeded. Please try again later.",
                )
            )
            response = JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content=payload.model_dump(),
                headers={"Retry-After": str(retry_after)},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
