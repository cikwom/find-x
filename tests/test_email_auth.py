from urllib.parse import urlparse, parse_qs

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_db
from app.database import Base
from app.limiter import limiter
from app.main import app
import app.routers.auth as auth_router


engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "true")
    monkeypatch.setattr(auth_router, "email_is_configured", lambda: True)
    sent = []
    monkeypatch.setattr(auth_router, "send_email", lambda to, subject, body: sent.append((to, subject, body)))
    monkeypatch.setattr(auth_router, "_send_action_email", lambda user, token, purpose: sent.append(
        (user.email, purpose, f"http://localhost/?{purpose}={token}")
    ))
    limiter.enabled = False
    limiter.reset()
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client, sent
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    limiter.enabled = False
    limiter.reset()


def register(client):
    return client.post("/auth/register", json={
        "email": "member@example.com",
        "display_name": "Find-X Member",
        "password": "a-long-test-password",
    })


def token_from(sent, purpose):
    link = sent[-1][2]
    return parse_qs(urlparse(link).query)[purpose][0]


def test_registration_requires_email_verification_and_token_is_one_time(client):
    api, sent = client
    response = register(api)
    assert response.status_code == 201
    assert response.json()["email_verified"] is False
    assert sent[-1][1] == "verify_email"
    token = token_from(sent, "verify_email")

    verified = api.post("/auth/verify-email", json={"token": token})
    assert verified.status_code == 200
    assert api.post("/auth/verify-email", json={"token": token}).status_code == 400
    login = api.post("/auth/login", data={"username": "member@example.com", "password": "a-long-test-password"})
    assert login.status_code == 200


def test_unverified_account_cannot_login(client):
    api, _ = client
    assert register(api).status_code == 201
    response = api.post("/auth/login", data={"username": "member@example.com", "password": "a-long-test-password"})
    assert response.status_code == 403


def test_password_reset_is_single_use_and_changes_password(client):
    api, sent = client
    register(api)
    api.post("/auth/verify-email", json={"token": token_from(sent, "verify_email")})

    response = api.post("/auth/forgot-password", json={"email": "member@example.com"})
    assert response.status_code == 200
    assert "If an account exists" in response.json()["message"]
    reset_token = token_from(sent, "reset_password")

    changed = api.post("/auth/reset-password", json={
        "token": reset_token,
        "new_password": "a-different-long-password",
    })
    assert changed.status_code == 200
    assert api.post("/auth/reset-password", json={
        "token": reset_token,
        "new_password": "another-long-password",
    }).status_code == 400
    assert api.post("/auth/login", data={
        "username": "member@example.com",
        "password": "a-long-test-password",
    }).status_code == 401
    assert api.post("/auth/login", data={
        "username": "member@example.com",
        "password": "a-different-long-password",
    }).status_code == 200


def test_forgot_password_does_not_disclose_unknown_email(client):
    api, sent = client
    response = api.post("/auth/forgot-password", json={"email": "missing@example.com"})
    assert response.status_code == 200
    assert "If an account exists" in response.json()["message"]
    assert sent == []
