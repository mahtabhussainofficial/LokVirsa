import asyncio
import logging
import time
from typing import Any

import httpx
import jwt
from jwt import PyJWK, PyJWTError

from app.core.exceptions import AuthenticationError

logger = logging.getLogger(__name__)

# Explicit asymmetric allowlist for Supabase JWKS verification (blocks alg=none/HS256 confusion).
ALLOWED_JWT_ALGORITHMS: tuple[str, ...] = ("ES256", "RS256", "EdDSA")


class JWKSClient:
    """Async JWKS fetcher with TTL caching and rotation-aware refresh cooldown."""

    def __init__(
        self,
        jwks_url: str,
        *,
        cache_ttl_seconds: int = 3600,
        timeout_seconds: float = 5.0,
        min_refresh_interval_seconds: float = 10.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.jwks_url = jwks_url
        self.cache_ttl_seconds = cache_ttl_seconds
        self.min_refresh_interval_seconds = min_refresh_interval_seconds
        self._owns_client = http_client is None
        self._http_client = http_client or httpx.AsyncClient(timeout=timeout_seconds)
        self._lock = asyncio.Lock()
        self._keys_by_kid: dict[str, dict[str, Any]] = {}
        self._expires_at: float = 0.0
        self._last_fetch_at: float = 0.0

    async def aclose(self) -> None:
        """Close the owned HTTP client if created by this instance."""
        if self._owns_client:
            await self._http_client.aclose()

    def _is_cache_valid(self, now: float) -> bool:
        return bool(self._keys_by_kid) and now < self._expires_at

    async def _fetch_jwks(self) -> dict[str, dict[str, Any]]:
        try:
            response = await self._http_client.get(self.jwks_url)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Failed to fetch Supabase JWKS: %s", type(exc).__name__)
            raise AuthenticationError() from exc

        raw_keys = payload.get("keys") if isinstance(payload, dict) else None
        if not isinstance(raw_keys, list):
            logger.warning("Invalid JWKS payload structure.")
            raise AuthenticationError()

        parsed: dict[str, dict[str, Any]] = {}
        for key in raw_keys:
            if isinstance(key, dict) and isinstance(key.get("kid"), str) and key["kid"]:
                parsed[key["kid"]] = key

        if not parsed:
            logger.warning("JWKS response contained no usable signing keys.")
            raise AuthenticationError()

        return parsed

    async def get_signing_key(self, kid: str) -> PyJWK:
        """Return the PyJWK matching `kid`, refreshing on expiry or key rotation."""
        now = time.monotonic()
        if self._is_cache_valid(now) and kid in self._keys_by_kid:
            return PyJWK.from_dict(self._keys_by_kid[kid])

        async with self._lock:
            now = time.monotonic()
            if self._is_cache_valid(now) and kid in self._keys_by_kid:
                return PyJWK.from_dict(self._keys_by_kid[kid])

            # Avoid hammering JWKS on repeated unknown-kid probes while still allowing rotation.
            cache_expired = not self._is_cache_valid(now)
            cooldown_elapsed = (now - self._last_fetch_at) >= self.min_refresh_interval_seconds
            if cache_expired or cooldown_elapsed:
                self._keys_by_kid = await self._fetch_jwks()
                fetched_at = time.monotonic()
                self._last_fetch_at = fetched_at
                self._expires_at = fetched_at + self.cache_ttl_seconds

            jwk_data = self._keys_by_kid.get(kid)
            if jwk_data is None:
                raise AuthenticationError()

            try:
                return PyJWK.from_dict(jwk_data)
            except PyJWTError as exc:
                logger.warning("Invalid JWK entry for kid=%s: %s", kid, type(exc).__name__)
                raise AuthenticationError() from exc


async def verify_supabase_jwt(
    token: str,
    *,
    jwks_client: JWKSClient,
    issuer: str,
    audience: str,
) -> dict[str, Any]:
    """Verify a Supabase Auth JWT against JWKS and return validated claims."""
    try:
        header = jwt.get_unverified_header(token)
    except PyJWTError as exc:
        raise AuthenticationError() from exc

    alg = header.get("alg")
    kid = header.get("kid")
    if not isinstance(alg, str) or alg not in ALLOWED_JWT_ALGORITHMS:
        raise AuthenticationError()
    if not isinstance(kid, str) or not kid.strip():
        raise AuthenticationError()

    signing_key = await jwks_client.get_signing_key(kid)

    try:
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=list(ALLOWED_JWT_ALGORITHMS),
            issuer=issuer,
            audience=audience,
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
    except (PyJWTError, ValueError) as exc:
        raise AuthenticationError() from exc

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise AuthenticationError()

    return claims
