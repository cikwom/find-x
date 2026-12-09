import pytest
from fastapi.testclient import TestClient

from app.main import app, parse_frontend_origins
from app.security import resolve_secret_key


def test_production_requires_explicit_long_secret():
    with pytest.raises(RuntimeError, match="Production requires SECRET_KEY"):
        resolve_secret_key(None, "production")


@pytest.mark.parametrize(
    "secret",
    ["short-secret", "replace-with-a-long-random-secret"],
)
def test_production_rejects_weak_or_example_secret(secret):
    with pytest.raises(RuntimeError, match="Production requires SECRET_KEY"):
        resolve_secret_key(secret, "production")


def test_production_accepts_unique_long_secret():
    secret = "a-unique-production-secret-that-is-long-enough-123456"
    assert resolve_secret_key(secret, "production") == secret


def test_development_can_generate_ephemeral_secret():
    assert len(resolve_secret_key(None, "development")) >= 32


def test_production_rejects_wildcard_cors_origin():
    with pytest.raises(RuntimeError, match="Wildcard CORS"):
        parse_frontend_origins("https://findx.example,*", "production")


def test_production_accepts_explicit_cors_origins():
    assert parse_frontend_origins(
        "https://findx.example, https://www.findx.example",
        "production",
    ) == ["https://findx.example", "https://www.findx.example"]


def test_development_allows_configured_wildcard_origin():
    assert parse_frontend_origins("*", "development") == ["*"]


def test_api_responses_include_security_headers():
    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert response.headers["Permissions-Policy"] == (
        "camera=(self), microphone=(), geolocation=(self)"
    )
