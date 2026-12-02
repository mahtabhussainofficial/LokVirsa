import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock
from uuid import UUID

import httpx
import jwt
import pytest
from app.core.config import get_settings
from app.core.security import JWKSClient
from app.main import create_app
from app.modules.auth.dependencies import get_authenticated_db_session
from app.modules.profiles.models import Profile, PunjabiScript
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from jwt.algorithms import ECAlgorithm
from sqlalchemy.ext.asyncio import AsyncSession

SUPABASE_URL = "https://project-ref.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"
USER_A_ID = "550e8400-e29b-41d4-a716-446655440001"
USER_B_ID = "550e8400-e29b-41d4-a716-446655440002"


def _create_ec_jwk(kid: str = "profiles-kid") -> tuple[ec.EllipticCurvePrivateKey, dict[str, Any]]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(ECAlgorithm.to_jwk(private_key.public_key()))
    jwk_dict["kid"] = kid
    jwk_dict["alg"] = "ES256"
    jwk_dict["use"] = "sig"
    return private_key, jwk_dict


def _issue_token(
    private_key: ec.EllipticCurvePrivateKey,
    *,
    sub: str = USER_A_ID,
    kid: str = "profiles-kid",
    exp_offset: int = 300,
) -> str:
    now = int(time.time())
    payload = {
        "sub": sub,
        "email": "learner@lokvirsa.example",
        "role": "authenticated",
        "iss": ISSUER,
        "aud": "authenticated",
        "iat": now,
        "exp": now + exp_offset,
    }
    return jwt.encode(payload, private_key, algorithm="ES256", headers={"kid": kid})


def _build_app_with_auth_and_fake_db(
    monkeypatch: pytest.MonkeyPatch,
    jwk_dict: dict[str, Any],
    store: dict[UUID, Profile],
) -> tuple[Any, httpx.AsyncClient]:
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    get_settings.cache_clear()
    test_app = create_app()

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [jwk_dict]})

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    fake_session = AsyncMock(spec=AsyncSession)

    async def override_db_session() -> AsyncIterator[AsyncSession]:
        yield fake_session

    test_app.dependency_overrides[get_authenticated_db_session] = override_db_session

    async def fake_get_by_id(_session: AsyncSession, user_id: UUID) -> Profile | None:
        return store.get(user_id)

    async def fake_create_if_absent(
        _session: AsyncSession,
        *,
        user_id: UUID,
        display_name: str,
        avatar_url: str | None = None,
        preferred_script: PunjabiScript = PunjabiScript.SHAHMUKHI,
    ) -> Profile:
        if user_id not in store:
            now = datetime.now(UTC)
            store[user_id] = Profile(
                id=user_id,
                display_name=display_name,
                avatar_url=avatar_url,
                preferred_script=preferred_script,
                created_at=now,
                updated_at=now,
            )
        return store[user_id]

    async def fake_update_fields(
        _session: AsyncSession,
        profile: Profile,
        *,
        updates: dict[str, Any],
    ) -> Profile:
        for key, value in updates.items():
            setattr(profile, key, value)
        profile.updated_at = datetime.now(UTC)
        return profile

    monkeypatch.setattr("app.modules.profiles.service.get_profile_by_id", fake_get_by_id)
    monkeypatch.setattr(
        "app.modules.profiles.service.create_profile_if_absent", fake_create_if_absent
    )
    monkeypatch.setattr("app.modules.profiles.service.update_profile_fields", fake_update_fields)

    return test_app, mock_http


def test_profiles_me_requires_valid_jwt(monkeypatch: pytest.MonkeyPatch) -> None:
    private_key, jwk_dict = _create_ec_jwk()
    test_app, mock_http = _build_app_with_auth_and_fake_db(monkeypatch, jwk_dict, {})
    expired_token = _issue_token(private_key, exp_offset=-60)

    try:
        with TestClient(test_app) as client:
            test_app.state.jwks_client = JWKSClient(JWKS_URL, http_client=mock_http)
            get_missing = client.get("/api/v1/profiles/me")
            patch_expired = client.patch(
                "/api/v1/profiles/me",
                headers={"Authorization": f"Bearer {expired_token}"},
                json={"display_name": "Updated"},
            )
    finally:
        get_settings.cache_clear()

    assert get_missing.status_code == 401
    assert get_missing.headers["www-authenticate"] == "Bearer"
    assert get_missing.json()["error"]["code"] == "UNAUTHORIZED"

    assert patch_expired.status_code == 401
    assert patch_expired.headers["www-authenticate"] == "Bearer"


def test_get_profiles_me_returns_404_when_missing_and_200_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private_key, jwk_dict = _create_ec_jwk()
    now = datetime.now(UTC)
    store = {
        UUID(USER_B_ID): Profile(
            id=UUID(USER_B_ID),
            display_name="User B",
            avatar_url=None,
            preferred_script=PunjabiScript.GURMUKHI,
            created_at=now,
            updated_at=now,
        )
    }
    test_app, mock_http = _build_app_with_auth_and_fake_db(monkeypatch, jwk_dict, store)
    token_a = _issue_token(private_key, sub=USER_A_ID)
    token_b = _issue_token(private_key, sub=USER_B_ID)

    try:
        with TestClient(test_app) as client:
            test_app.state.jwks_client = JWKSClient(JWKS_URL, http_client=mock_http)
            missing_resp = client.get(
                "/api/v1/profiles/me",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            ok_resp = client.get(
                "/api/v1/profiles/me",
                headers={"Authorization": f"Bearer {token_b}"},
            )
    finally:
        get_settings.cache_clear()

    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "PROFILE_NOT_FOUND"

    assert ok_resp.status_code == 200
    assert ok_resp.json()["data"]["id"] == USER_B_ID
    assert ok_resp.json()["data"]["display_name"] == "User B"
    assert ok_resp.json()["data"]["preferred_script"] == "gurmukhi"
    assert ok_resp.headers["x-request-id"]


def test_patch_profiles_me_updates_own_profile_and_isolates_other_users(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private_key, jwk_dict = _create_ec_jwk()
    now = datetime.now(UTC)
    store = {
        UUID(USER_B_ID): Profile(
            id=UUID(USER_B_ID),
            display_name="User B Original",
            avatar_url=None,
            preferred_script=PunjabiScript.ROMAN,
            created_at=now,
            updated_at=now,
        )
    }
    test_app, mock_http = _build_app_with_auth_and_fake_db(monkeypatch, jwk_dict, store)
    token_a = _issue_token(private_key, sub=USER_A_ID)

    try:
        with TestClient(test_app) as client:
            test_app.state.jwks_client = JWKSClient(JWKS_URL, http_client=mock_http)
            patch_resp = client.patch(
                "/api/v1/profiles/me",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "display_name": "  Amrita Pritam ",
                    "avatar_url": "https://cdn.example/amrita.png",
                    "preferred_script": "gurmukhi",
                },
            )
    finally:
        get_settings.cache_clear()

    assert patch_resp.status_code == 200
    data = patch_resp.json()["data"]
    assert data["id"] == USER_A_ID
    assert data["display_name"] == "Amrita Pritam"
    assert data["avatar_url"] == "https://cdn.example/amrita.png"
    assert data["preferred_script"] == "gurmukhi"
    # User B's profile must remain untouched.
    assert store[UUID(USER_B_ID)].display_name == "User B Original"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"display_name": "   "},
        {"display_name": None},
        {"preferred_script": None},
        {"preferred_script": "latin"},
        {"avatar_url": "ftp://invalid.example/a.png"},
        {"display_name": "Valid", "id": USER_B_ID},
        {"display_name": "Valid", "user_id": USER_B_ID},
    ],
)
def test_patch_profiles_me_rejects_invalid_and_empty_updates(
    monkeypatch: pytest.MonkeyPatch,
    payload: dict[str, Any],
) -> None:
    private_key, jwk_dict = _create_ec_jwk()
    test_app, mock_http = _build_app_with_auth_and_fake_db(monkeypatch, jwk_dict, {})
    token_a = _issue_token(private_key, sub=USER_A_ID)

    try:
        with TestClient(test_app) as client:
            test_app.state.jwks_client = JWKSClient(JWKS_URL, http_client=mock_http)
            response = client.patch(
                "/api/v1/profiles/me",
                headers={"Authorization": f"Bearer {token_a}"},
                json=payload,
            )
    finally:
        get_settings.cache_clear()

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
