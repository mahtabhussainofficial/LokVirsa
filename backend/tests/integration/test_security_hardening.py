import pytest
from app.core.config import Settings, get_settings
from app.core.rate_limit import InMemoryRateLimiter
from app.main import create_app
from app.modules.profiles.schemas import ProfileUpdateRequest
from fastapi.testclient import TestClient
from pydantic import ValidationError


def test_security_headers_present_and_hsts_enabled_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dev_app = create_app()
    with TestClient(dev_app) as dev_client:
        dev_response = dev_client.get("/api/v1/health")

    assert dev_response.status_code == 200
    assert dev_response.headers["x-content-type-options"] == "nosniff"
    assert dev_response.headers["x-frame-options"] == "DENY"
    assert dev_response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert dev_response.headers["permissions-policy"] == (
        "camera=(), microphone=(), geolocation=()"
    )
    assert "strict-transport-security" not in dev_response.headers

    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    try:
        prod_app = create_app()
        with TestClient(prod_app) as prod_client:
            prod_response = prod_client.get("/api/v1/health")
    finally:
        get_settings.cache_clear()

    assert prod_response.status_code == 200
    assert (
        prod_response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
    )


def test_rate_limit_middleware_enforces_general_and_sensitive_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS", "3")
    monkeypatch.setenv("RATE_LIMIT_SENSITIVE_REQUESTS", "2")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    get_settings.cache_clear()
    try:
        app = create_app()
        with TestClient(app) as client:
            # Liveness probe is exempt from rate limiting.
            for _ in range(5):
                assert client.get("/api/v1/health").status_code == 200

            # General bucket allows 3 requests, then returns 429 with CORS + X-Request-ID.
            for _ in range(3):
                resp = client.get(
                    "/api/v1/does-not-exist",
                    headers={"Origin": "http://localhost:3000"},
                )
                assert resp.status_code == 404

            limited = client.get(
                "/api/v1/does-not-exist",
                headers={"Origin": "http://localhost:3000"},
            )
            assert limited.status_code == 429
            assert limited.headers["retry-after"]
            assert limited.headers["x-request-id"]
            assert limited.headers["access-control-allow-origin"] == "http://localhost:3000"
            assert limited.json()["error"]["code"] == "TOO_MANY_REQUESTS"

            # Sensitive bucket (/api/v1/auth/me) has a separate stricter limit of 2.
            assert client.get("/api/v1/auth/me").status_code == 401
            assert client.get("/api/v1/auth/me").status_code == 401
            sensitive_limited = client.get("/api/v1/auth/me")
            assert sensitive_limited.status_code == 429
            assert sensitive_limited.json()["error"]["code"] == "TOO_MANY_REQUESTS"
    finally:
        get_settings.cache_clear()


def test_in_memory_rate_limiter_bounds_tracked_keys() -> None:
    limiter = InMemoryRateLimiter(max_requests=2, window_seconds=60, max_tracked_keys=2)
    assert limiter.check("ip-1")[0] is True
    assert limiter.check("ip-2")[0] is True
    assert limiter.check("ip-3")[0] is True
    assert len(limiter._buckets) == 2


def test_production_settings_reject_db_echo_and_insecure_non_local_cors() -> None:
    with pytest.raises(ValidationError, match="db_echo"):
        Settings(app_env="production", db_echo=True)

    with pytest.raises(ValidationError, match="https://"):
        Settings(app_env="production", cors_origins="http://lokvirsa.org")

    valid_prod = Settings(
        app_env="production",
        db_echo=False,
        cors_origins="https://lokvirsa.org",
    )
    assert valid_prod.cors_origin_list == ["https://lokvirsa.org"]


def test_profile_update_rejects_malformed_avatar_url_without_host() -> None:
    with pytest.raises(ValidationError, match="avatar_url"):
        ProfileUpdateRequest(avatar_url="https://")
