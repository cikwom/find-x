from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import app
from app.auth import get_db
from app.routers.items import get_db as get_items_db

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client():
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_items_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def register_and_login(client, email="owner@example.com"):
    registered = client.post("/auth/register", json={
        "email": email,
        "display_name": "Test Owner",
        "password": "a-long-test-password",
    })
    assert registered.status_code == 201
    login = client.post("/auth/login", data={
        "username": email,
        "password": "a-long-test-password",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def create_found_item(client):
    response = client.post("/items", json={
        "name": "Silver wristwatch",
        "description": "Silver wristwatch with a dark blue face and leather strap.",
        "category": "Accessories",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "found",
    })
    assert response.status_code == 201
    return response.json()["id"]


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


def test_claim_requires_authentication(client):
    item_id = create_found_item(client)
    response = client.post("/claims", json={
        "item_id": item_id,
        "evidence_type": "distinctive_features",
        "evidence_details": "There is a small scratch near the clasp.",
    })
    assert response.status_code == 401


def test_claim_evidence_is_private_to_claimant(client):
    item_id = create_found_item(client)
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
    item_id = create_found_item(client)
    headers = register_and_login(client)
    payload = {
        "item_id": item_id,
        "evidence_type": "receipt",
        "evidence_details": "I can provide the original purchase receipt with matching date.",
    }
    assert client.post("/claims", headers=headers, json=payload).status_code == 201
    assert client.post("/claims", headers=headers, json=payload).status_code == 409
    assert client.post("/claims", headers=headers, json={**payload, "item_id": 9999}).status_code == 404


def test_claim_evidence_must_be_substantive(client):
    headers = register_and_login(client)
    item_id = create_found_item(client)
    response = client.post("/claims", headers=headers, json={
        "item_id": item_id,
        "evidence_type": "other",
        "evidence_details": "It is mine.",
    })
    assert response.status_code == 422
