from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import routers.health as health_router
from app.main import app

client = TestClient(app)


def clamav_version(timestamp):
    return f"ClamAV 1.5.1/27891/{timestamp.strftime('%a %b %d %H:%M:%S %Y')}"


class FakeScanner:
    def __init__(self, version):
        self.version_string = version

    def ping(self):
        return "PONG"

    def version(self):
        return self.version_string


def test_root_welcome_message():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["message"] == "Welcome to Find-X"


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_database_and_local_storage(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "memory://")
    monkeypatch.delenv("CLAMAV_HOST", raising=False)
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "false")
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "false")
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["checks"]["database"] == "ok"
    assert response.json()["checks"]["file_storage"] in {"local", "s3"}
    assert response.json()["checks"]["email_delivery"] == "skipped"
    assert response.json()["checks"]["malware_signatures"] == "skipped"


def test_readiness_fails_when_required_email_delivery_is_not_configured(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "memory://")
    monkeypatch.delenv("CLAMAV_HOST", raising=False)
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "false")
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "true")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"]["checks"]["email_delivery"] == "unavailable"


def test_readiness_reports_required_email_delivery_as_configured(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "memory://")
    monkeypatch.delenv("CLAMAV_HOST", raising=False)
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "false")
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "true")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@example.test")

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json()["checks"]["email_delivery"] == "configured"


def test_readiness_reports_signature_age_and_fails_when_stale(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "memory://")
    monkeypatch.setenv("CLAMAV_HOST", "clamav")
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")
    monkeypatch.setenv("CLAMAV_MAX_SIGNATURE_AGE_HOURS", "48")
    stale_version = clamav_version(datetime.now(timezone.utc) - timedelta(days=4))
    monkeypatch.setattr(
        health_router.clamd,
        "ClamdNetworkSocket",
        lambda **kwargs: FakeScanner(stale_version),
    )

    response = client.get("/health/ready")

    assert response.status_code == 503
    checks = response.json()["detail"]["checks"]
    assert checks["malware_scanner"] == "ok"
    assert checks["malware_signatures"] == "stale"
    assert checks["malware_signature_age_hours"] > 48


def test_readiness_reports_fresh_signature_age(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "memory://")
    monkeypatch.setenv("CLAMAV_HOST", "clamav")
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")
    monkeypatch.setenv("CLAMAV_MAX_SIGNATURE_AGE_HOURS", "48")
    fresh_version = clamav_version(datetime.now(timezone.utc) - timedelta(hours=2))
    monkeypatch.setattr(
        health_router.clamd,
        "ClamdNetworkSocket",
        lambda **kwargs: FakeScanner(fresh_version),
    )

    response = client.get("/health/ready")

    assert response.status_code == 200
    checks = response.json()["checks"]
    assert checks["malware_signatures"] == "fresh"
    assert checks["malware_signature_age_hours"] <= 48
