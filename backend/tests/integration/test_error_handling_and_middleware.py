from uuid import UUID

import pytest
from app.core.config import get_settings
from app.main import create_app
from fastapi import HTTPException, status
from fastapi.testclient import TestClient


def _create_test_app_with_error_routes() -> TestClient:
    test_app = create_app()

    @test_app.get("/_test/unhandled-error")
    async def unhandled_error() -> None:
        raise RuntimeError("secret internal failure")

    @test_app.get("/_test/http-401")
    async def http_401() -> None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    @test_app.get("/_test/http-503")
    async def http_503() -> None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="db host 10.0.0.5 down",
            headers={"Retry-After": "30"},
        )

    return TestClient(test_app, raise_server_exceptions=False)


def test_unhandled_500_includes_cors_and_request_id_without_leaking_details() -> None:
    with _create_test_app_with_error_routes() as client:
        response = client.get(
            "/_test/unhandled-error",
            headers={
                "Origin": "http://localhost:3000",
                "X-Request-ID": "req-500-test",
            },
        )

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert response.headers["x-request-id"] == "req-500-test"
    assert "secret internal failure" not in response.text
    assert response.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred.",
            "details": [],
        }
    }


def test_request_id_present_on_success_and_error_responses() -> None:
    with _create_test_app_with_error_routes() as client:
        ok_response = client.get("/api/v1/health", headers={"X-Request-ID": "req-ok-123"})
        not_found_response = client.get("/api/v1/does-not-exist")
        error_500_response = client.get("/_test/unhandled-error")

    assert ok_response.status_code == 200
    assert ok_response.headers["x-request-id"] == "req-ok-123"
    assert ok_response.json()["meta"]["request_id"] == "req-ok-123"

    assert not_found_response.status_code == 404
    assert not_found_response.headers["x-request-id"]

    assert error_500_response.status_code == 500
    assert error_500_response.headers["x-request-id"]


def test_http_exception_preserves_headers_and_uses_machine_readable_codes() -> None:
    with _create_test_app_with_error_routes() as client:
        unauthorized_response = client.get("/_test/http-401")
        method_not_allowed_response = client.post("/api/v1/health")

    assert unauthorized_response.status_code == 401
    assert unauthorized_response.headers["www-authenticate"] == "Bearer"
    assert unauthorized_response.headers["x-request-id"]
    assert unauthorized_response.json() == {
        "error": {
            "code": "UNAUTHORIZED",
            "message": "Authentication required.",
            "details": [],
        }
    }

    assert method_not_allowed_response.status_code == 405
    assert "allow" in method_not_allowed_response.headers
    assert method_not_allowed_response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_http_5xx_exception_sanitizes_internal_details_and_preserves_headers() -> None:
    with _create_test_app_with_error_routes() as client:
        response = client.get(
            "/_test/http-503",
            headers={"Origin": "http://localhost:3000"},
        )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "30"
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["x-request-id"]
    assert "10.0.0.5" not in response.text
    assert response.json() == {
        "error": {
            "code": "SERVICE_UNAVAILABLE",
            "message": "An unexpected error occurred.",
            "details": [],
        }
    }


def test_cors_exposes_request_id_and_rejects_invalid_request_id() -> None:
    invalid_request_id = "bad id with spaces and way too long " + ("x" * 64)
    with _create_test_app_with_error_routes() as client:
        response = client.get(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:3000",
                "X-Request-ID": invalid_request_id,
            },
        )

    assert response.status_code == 200
    assert "x-request-id" in response.headers.get("access-control-expose-headers", "").lower()
    generated_id = response.headers["x-request-id"]
    assert generated_id != invalid_request_id
    assert UUID(generated_id).version == 4


def test_production_hides_openapi_docs_and_health_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    try:
        prod_app = create_app()
        with TestClient(prod_app) as client:
            assert client.get("/docs").status_code == 404
            assert client.get("/redoc").status_code == 404
            assert client.get("/openapi.json").status_code == 404
            health_response = client.get("/api/v1/health")
    finally:
        get_settings.cache_clear()

    assert health_response.status_code == 200
    data = health_response.json()["data"]
    assert data["status"] == "ok"
    assert data["version"] is None
    assert data["environment"] is None
