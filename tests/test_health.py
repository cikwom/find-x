from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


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
