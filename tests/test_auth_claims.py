from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import app
from app.auth import get_db as get_auth_db
from app.limiter import limiter
from app.routers.items import get_db as get_items_db

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client():
    limiter.enabled = False
    limiter.reset()
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_auth_db] = override_get_db
    app.dependency_overrides[get_items_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    limiter.enabled = False
    limiter.reset()


def register_and_login(client, email="owner@example.com"):
    registered = client.post("/auth/register", json={
        "email": email,
        "display_name": "Test Owner",
        "password": "a-long-test-password",
    })
    assert registered.status_code == 201
    login = client.post("/auth/login", data={
        "username": email.strip(),
        "password": "a-long-test-password",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def create_found_item(client):
    owner_headers = register_and_login(client, "finder@example.com")
    response = client.post("/items", headers=owner_headers, json={
        "name": "Silver wristwatch",
        "description": "Silver wristwatch with a dark blue face and leather strap.",
        "category": "Accessories",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "found",
    })
    assert response.status_code == 201
    return response.json()["id"], owner_headers


def test_register_login_and_current_user(client):
    headers = register_and_login(client, "  OWNER@example.com ")
    response = client.get("/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["email"] == "owner@example.com"
    assert "password_hash" not in response.json()


def test_duplicate_email_is_rejected_case_insensitively(client):
    client.post("/auth/register", json={
        "email": "owner@example.com",
        "display_name": "First Owner",
        "password": "a-long-test-password",
    })
    response = client.post("/auth/register", json={
        "email": "OWNER@example.com",
        "display_name": "Second Owner",
        "password": "another-long-password",
    })
    assert response.status_code == 409


def test_login_rejects_wrong_password(client):
    client.post("/auth/register", json={
        "email": "owner@example.com",
        "display_name": "Test Owner",
        "password": "a-long-test-password",
    })
    response = client.post("/auth/login", data={
        "username": "owner@example.com",
        "password": "incorrect-password",
    })
    assert response.status_code == 401


def test_login_is_rate_limited(client):
    limiter.enabled = True
    for _ in range(5):
        response = client.post("/auth/login", data={
            "username": "missing@example.com",
            "password": "incorrect-password",
        })
        assert response.status_code == 401
    limited = client.post("/auth/login", data={
        "username": "missing@example.com",
        "password": "incorrect-password",
    })
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers


def test_registration_is_rate_limited(client):
    limiter.enabled = True
    for index in range(3):
        response = client.post("/auth/register", json={
            "email": f"user{index}@example.com",
            "display_name": "New User",
            "password": "a-long-test-password",
        })
        assert response.status_code == 201
    limited = client.post("/auth/register", json={
        "email": "fourth@example.com",
        "display_name": "New User",
        "password": "a-long-test-password",
    })
    assert limited.status_code == 429


def test_claim_requires_authentication(client):
    item_id, _ = create_found_item(client)
    response = client.post("/claims", json={
        "item_id": item_id,
        "evidence_type": "distinctive_features",
        "evidence_details": "There is a small scratch near the clasp.",
    })
    assert response.status_code == 401


def test_claim_evidence_is_private_to_claimant(client):
    item_id, _ = create_found_item(client)
    claimant_headers = register_and_login(client, "claimant@example.com")
    claim = client.post("/claims", headers=claimant_headers, json={
        "item_id": item_id,
        "evidence_type": "distinctive_features",
        "evidence_details": "There is a tiny engraving inside the clasp reading A7K.",
    })
    assert claim.status_code == 201
    assert claim.json()["status"] == "pending"

    public_listing = client.get(f"/items/{item_id}")
    assert public_listing.status_code == 200
    assert "A7K" not in public_listing.text

    other_headers = register_and_login(client, "other@example.com")
    assert client.get("/claims/me", headers=other_headers).json() == []
    own_claims = client.get("/claims/me", headers=claimant_headers)
    assert own_claims.status_code == 200
    assert own_claims.json()[0]["evidence_details"].endswith("A7K.")


def test_duplicate_claim_and_inactive_item_are_rejected(client):
    item_id, _ = create_found_item(client)
    headers = register_and_login(client, "claimant@example.com")
    payload = {
        "item_id": item_id,
        "evidence_type": "receipt",
        "evidence_details": "I can provide the original purchase receipt with matching date.",
    }
    assert client.post("/claims", headers=headers, json=payload).status_code == 201
    assert client.post("/claims", headers=headers, json=payload).status_code == 409
    assert client.post("/claims", headers=headers, json={**payload, "item_id": 9999}).status_code == 404


def test_claim_evidence_must_be_substantive(client):
    item_id, _ = create_found_item(client)
    headers = register_and_login(client, "claimant@example.com")
    response = client.post("/claims", headers=headers, json={
        "item_id": item_id,
        "evidence_type": "other",
        "evidence_details": "It is mine.",
    })
    assert response.status_code == 422


def test_finder_cannot_claim_own_listing(client):
    item_id, finder_headers = create_found_item(client)
    response = client.post("/claims", headers=finder_headers, json={
        "item_id": item_id,
        "evidence_type": "distinctive_features",
        "evidence_details": "I am the original owner of this item and can prove it.",
    })
    assert response.status_code == 403


def test_lost_listing_cannot_be_claimed(client):
    finder_headers = register_and_login(client, "lost-reporter@example.com")
    item = client.post("/items", headers=finder_headers, json={
        "name": "Missing laptop",
        "description": "A silver laptop reported missing near the bus terminal.",
        "category": "Electronics",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "lost",
    })
    claimant_headers = register_and_login(client, "lost-claimant@example.com")
    response = client.post("/claims", headers=claimant_headers, json={
        "item_id": item.json()["id"],
        "evidence_type": "other",
        "evidence_details": "I have a detailed proof that I own this particular laptop.",
    })
    assert response.status_code == 409
