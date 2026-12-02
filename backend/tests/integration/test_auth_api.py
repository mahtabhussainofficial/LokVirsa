import json
import time
from typing import Any

import httpx
import jwt
import pytest
from app.core.config import get_settings
from app.core.security import JWKSClient
from app.main import create_app
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from jwt.algorithms import ECAlgorithm

SUPABASE_URL = "https://project-ref.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"


def _create_ec_jwk(kid: str = "test-kid") -> tuple[ec.EllipticCurvePrivateKey, dict[str, Any]]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(ECAlgorithm.to_jwk(private_key.public_key()))
    jwk_dict["kid"] = kid
    jwk_dict["alg"] = "ES256"
    jwk_dict["use"] = "sig"
    return private_key, jwk_dict


def _issue_token(
    private_key: ec.EllipticCurvePrivateKey,
    *,
    kid: str = "test-kid",
    iss: str = ISSUER,
    aud: str = "authenticated",
    exp_offset: int = 300,
) -> str:
    now = int(time.time())
    payload = {
        "sub": "550e8400-e29b-41d4-a716-446655440000",
        "email": "learner@lokvirsa.example",
        "role": "authenticated",
        "aal": "aal1",
        "session_id": "sess-001",
        "app_metadata": {"provider": "email"},
        "user_metadata": {"preferred_script": "shahmukhi"},
        "iss": iss,
        "aud": aud,
        "iat": now,
        "exp": now + exp_offset,
    }
    return jwt.encode(payload, private_key, algorithm="ES256", headers={"kid": kid})


def _configure_auth_app(
    monkeypatch: pytest.MonkeyPatch,
    jwk_dict: dict[str, Any],
) -> tuple[Any, httpx.AsyncClient]:
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    get_settings.cache_clear()
    test_app = create_app()

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [jwk_dict]})

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return test_app, mock_http


def test_auth_me_returns_authenticated_user_for_valid_jwt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private_key, jwk_dict = _create_ec_jwk()
    test_app, mock_http = _configure_auth_app(monkeypatch, jwk_dict)

    try:
        with TestClient(test_app) as client:
            test_app.state.jwks_client = JWKSClient(JWKS_URL, http_client=mock_http)
            token = _issue_token(private_key)
            response = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
    finally:
        get_settings.cache_clear()

    assert response.status_code == 200
    body = response.json()
    assert body["data"] == {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "email": "learner@lokvirsa.example",
        "role": "authenticated",
        "aal": "aal1",
        "session_id": "sess-001",
        "app_metadata": {"provider": "email"},
        "user_metadata": {"preferred_script": "shahmukhi"},
    }
    assert body["meta"]["request_id"]
    assert response.headers["x-request-id"] == body["meta"]["request_id"]


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic abcdef"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer malformed-token"},
    ],
)
def test_auth_me_rejects_missing_or_malformed_bearer_tokens(
    monkeypatch: pytest.MonkeyPatch,
    headers: dict[str, str],
) -> None:
    _, jwk_dict = _create_ec_jwk()
    test_app, mock_http = _configure_auth_app(monkeypatch, jwk_dict)

    try:
        with TestClient(test_app) as client:
            test_app.state.jwks_client = JWKSClient(JWKS_URL, http_client=mock_http)
            response = client.get("/api/v1/auth/me", headers=headers)
    finally:
        get_settings.cache_clear()

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["x-request-id"]
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_auth_me_rejects_expired_wrong_signature_issuer_and_audience(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private_key, jwk_dict = _create_ec_jwk()
    wrong_key, _ = _create_ec_jwk()
    test_app, mock_http = _configure_auth_app(monkeypatch, jwk_dict)

    bad_tokens = [
        _issue_token(private_key, exp_offset=-30),
        _issue_token(wrong_key),
        _issue_token(private_key, iss="https://wrong.supabase.co/auth/v1"),
        _issue_token(private_key, aud="anon"),
    ]

    try:
        with TestClient(test_app) as client:
            test_app.state.jwks_client = JWKSClient(JWKS_URL, http_client=mock_http)
            for token in bad_tokens:
                response = client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert response.status_code == 401
                assert response.headers["www-authenticate"] == "Bearer"
                assert response.json() == {
                    "error": {
                        "code": "UNAUTHORIZED",
                        "message": "Invalid or expired authentication token.",
                        "details": [],
                    }
                }
    finally:
        get_settings.cache_clear()


def test_auth_me_fails_closed_when_supabase_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_JWKS_URL", "")
    monkeypatch.setenv("SUPABASE_JWT_ISSUER", "")
    get_settings.cache_clear()

    try:
        test_app = create_app()
        with TestClient(test_app) as client:
            response = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer some.jwt.token"},
            )
    finally:
        get_settings.cache_clear()

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
