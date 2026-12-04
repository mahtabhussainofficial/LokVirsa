import json
import time
from typing import Any

import httpx
import jwt
import pytest
from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import JWKSClient, verify_supabase_jwt
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm
from pydantic import ValidationError

ISSUER = "https://project-ref.supabase.co/auth/v1"
JWKS_URL = "https://project-ref.supabase.co/auth/v1/.well-known/jwks.json"
AUDIENCE = "authenticated"


def _generate_ec_keypair(kid: str) -> tuple[ec.EllipticCurvePrivateKey, dict[str, Any]]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(ECAlgorithm.to_jwk(private_key.public_key()))
    jwk_dict["kid"] = kid
    jwk_dict["alg"] = "ES256"
    jwk_dict["use"] = "sig"
    return private_key, jwk_dict


def _make_token(
    private_key: ec.EllipticCurvePrivateKey,
    *,
    kid: str = "key-1",
    alg: str = "ES256",
    sub: str | None = "user-123",
    iss: str | None = ISSUER,
    aud: str | None = AUDIENCE,
    exp_offset: int = 300,
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {"iat": now}
    if exp_offset is not None:
        payload["exp"] = now + exp_offset
    if sub is not None:
        payload["sub"] = sub
    if iss is not None:
        payload["iss"] = iss
    if aud is not None:
        payload["aud"] = aud

    headers = {"kid": kid} if kid else {}
    return jwt.encode(payload, private_key, algorithm=alg, headers=headers)


def test_settings_supabase_url_derivation_and_validation() -> None:
    settings = Settings(supabase_url="https://demo.supabase.co/")
    assert settings.supabase_url == "https://demo.supabase.co"
    assert settings.resolved_supabase_jwt_issuer == "https://demo.supabase.co/auth/v1"
    assert (
        settings.resolved_supabase_jwks_url
        == "https://demo.supabase.co/auth/v1/.well-known/jwks.json"
    )

    with pytest.raises(ValidationError):
        Settings(supabase_url="ftp://invalid.supabase.co")

    with pytest.raises(ValidationError):
        Settings(supabase_jwt_audience="   ")


def test_settings_supabase_urls_enforce_https_outside_development() -> None:
    # Development allows local HTTP URLs as well as HTTPS.
    dev_settings = Settings(
        app_env="development",
        supabase_url="http://127.0.0.1:54321/",
        supabase_jwt_issuer="http://127.0.0.1:54321/auth/v1",
        supabase_jwks_url="http://127.0.0.1:54321/auth/v1/.well-known/jwks.json",
    )
    assert dev_settings.supabase_url == "http://127.0.0.1:54321"
    assert dev_settings.resolved_supabase_jwt_issuer == "http://127.0.0.1:54321/auth/v1"

    # Production, staging, and test must reject plaintext HTTP on any Supabase URL field.
    for env in ("test", "staging", "production"):
        with pytest.raises(ValidationError, match="https://"):
            Settings(app_env=env, supabase_url="http://project.supabase.co")
        with pytest.raises(ValidationError, match="https://"):
            Settings(app_env=env, supabase_jwt_issuer="http://project.supabase.co/auth/v1")
        with pytest.raises(ValidationError, match="https://"):
            Settings(
                app_env=env,
                supabase_jwks_url="http://project.supabase.co/auth/v1/.well-known/jwks.json",
            )

        # HTTPS succeeds in non-development environments.
        https_settings = Settings(
            app_env=env,
            supabase_url="https://project.supabase.co/",
            supabase_jwt_issuer="https://project.supabase.co/auth/v1/",
            supabase_jwks_url="https://project.supabase.co/auth/v1/.well-known/jwks.json",
        )
        assert https_settings.supabase_url == "https://project.supabase.co"
        assert https_settings.resolved_supabase_jwt_issuer == "https://project.supabase.co/auth/v1"

    # Reject malformed URLs, missing hosts, and unsupported schemes even in development.
    for bad_url in ("https://", "https:///auth/v1", "https://:443", "ftp://host", "not-a-url"):
        with pytest.raises(ValidationError):
            Settings(app_env="development", supabase_url=bad_url)
        with pytest.raises(ValidationError):
            Settings(app_env="development", supabase_jwt_issuer=bad_url)
        with pytest.raises(ValidationError):
            Settings(app_env="development", supabase_jwks_url=bad_url)


@pytest.mark.anyio
async def test_jwks_caching_and_key_rotation() -> None:
    key1, jwk1 = _generate_ec_keypair("key-1")
    key2, jwk2 = _generate_ec_keypair("key-2")
    active_keys = [jwk1]
    fetch_count = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal fetch_count
        fetch_count += 1
        return httpx.Response(200, json={"keys": active_keys})

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    jwks_client = JWKSClient(
        JWKS_URL,
        cache_ttl_seconds=3600,
        min_refresh_interval_seconds=0.0,
        http_client=http_client,
    )

    try:
        token1 = _make_token(key1, kid="key-1")
        claims1 = await verify_supabase_jwt(
            token1,
            jwks_client=jwks_client,
            issuer=ISSUER,
            audience=AUDIENCE,
        )
        assert claims1["sub"] == "user-123"
        assert fetch_count == 1

        # Second call with same kid must hit the cache.
        claims1_cached = await verify_supabase_jwt(
            token1,
            jwks_client=jwks_client,
            issuer=ISSUER,
            audience=AUDIENCE,
        )
        assert claims1_cached["sub"] == "user-123"
        assert fetch_count == 1

        # Simulate key rotation: JWKS now serves key-2.
        active_keys = [jwk2]
        token2 = _make_token(key2, kid="key-2")
        claims2 = await verify_supabase_jwt(
            token2,
            jwks_client=jwks_client,
            issuer=ISSUER,
            audience=AUDIENCE,
        )
        assert claims2["sub"] == "user-123"
        assert fetch_count == 2
    finally:
        await http_client.aclose()


@pytest.mark.anyio
async def test_jwks_unknown_kid_respects_refresh_cooldown() -> None:
    key1, jwk1 = _generate_ec_keypair("key-1")
    unknown_key, _ = _generate_ec_keypair("unknown-kid")
    fetch_count = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal fetch_count
        fetch_count += 1
        return httpx.Response(200, json={"keys": [jwk1]})

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    jwks_client = JWKSClient(
        JWKS_URL,
        cache_ttl_seconds=3600,
        min_refresh_interval_seconds=60.0,
        http_client=http_client,
    )

    try:
        # Warm cache with valid key.
        await verify_supabase_jwt(
            _make_token(key1, kid="key-1"),
            jwks_client=jwks_client,
            issuer=ISSUER,
            audience=AUDIENCE,
        )
        assert fetch_count == 1

        # Repeated unknown kid within cooldown must not refetch JWKS.
        with pytest.raises(AuthenticationError):
            await verify_supabase_jwt(
                _make_token(unknown_key, kid="unknown-kid"),
                jwks_client=jwks_client,
                issuer=ISSUER,
                audience=AUDIENCE,
            )
        assert fetch_count == 1
    finally:
        await http_client.aclose()


@pytest.mark.anyio
async def test_verify_supabase_jwt_rejects_invalid_tokens() -> None:
    key1, jwk1 = _generate_ec_keypair("key-1")
    wrong_key, _ = _generate_ec_keypair("key-1")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [jwk1]})

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    jwks_client = JWKSClient(JWKS_URL, http_client=http_client)

    try:
        # Expired token
        with pytest.raises(AuthenticationError):
            await verify_supabase_jwt(
                _make_token(key1, exp_offset=-60),
                jwks_client=jwks_client,
                issuer=ISSUER,
                audience=AUDIENCE,
            )

        # Invalid signature
        with pytest.raises(AuthenticationError):
            await verify_supabase_jwt(
                _make_token(wrong_key),
                jwks_client=jwks_client,
                issuer=ISSUER,
                audience=AUDIENCE,
            )

        # Wrong issuer
        with pytest.raises(AuthenticationError):
            await verify_supabase_jwt(
                _make_token(key1, iss="https://evil.example/auth/v1"),
                jwks_client=jwks_client,
                issuer=ISSUER,
                audience=AUDIENCE,
            )

        # Wrong audience
        with pytest.raises(AuthenticationError):
            await verify_supabase_jwt(
                _make_token(key1, aud="service_role"),
                jwks_client=jwks_client,
                issuer=ISSUER,
                audience=AUDIENCE,
            )

        # Missing subject
        with pytest.raises(AuthenticationError):
            await verify_supabase_jwt(
                _make_token(key1, sub=""),
                jwks_client=jwks_client,
                issuer=ISSUER,
                audience=AUDIENCE,
            )

        # Disallowed symmetric algorithm (algorithm confusion attempt)
        hs_token = jwt.encode(
            {"sub": "user-123", "iss": ISSUER, "aud": AUDIENCE, "exp": int(time.time()) + 300},
            "not-a-real-secret",
            algorithm="HS256",
            headers={"kid": "key-1"},
        )
        with pytest.raises(AuthenticationError):
            await verify_supabase_jwt(
                hs_token,
                jwks_client=jwks_client,
                issuer=ISSUER,
                audience=AUDIENCE,
            )

        # Malformed token
        with pytest.raises(AuthenticationError):
            await verify_supabase_jwt(
                "not.a.jwt",
                jwks_client=jwks_client,
                issuer=ISSUER,
                audience=AUDIENCE,
            )
    finally:
        await http_client.aclose()
