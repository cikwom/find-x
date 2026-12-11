import io
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_db
from app.database import Base
from app.main import app
from app.models.user import User
from app.routers.items import get_db as get_items_db
from app.routers import identity_documents
from app import storage

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_PRIVATE_DIR", tmp_path / "private")
    monkeypatch.setattr(identity_documents, "scan_upload", lambda data: None)
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_items_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def account(client, email):
    response = client.post("/auth/register", json={
        "email": email, "display_name": "Find-X Member", "password": "a-long-test-password",
    })
    assert response.status_code == 201
    token = client.post("/auth/login", data={"username": email, "password": "a-long-test-password"})
    assert token.status_code == 200
    return {"Authorization": f"Bearer {token.json()['access_token']}"}


def conversation(client):
    finder = account(client, "identity-finder@example.com")
    item = client.post("/items", headers=finder, json={
        "name": "Found phone", "description": "A phone found near the community market.",
        "category": "Electronics", "location": "Kano, Nigeria",
        "date_reported": date.today().isoformat(), "item_type": "found",
    })
    claimant = account(client, "identity-claimant@example.com")
    claim = client.post("/claims", headers=claimant, json={
        "item_id": item.json()["id"], "evidence_type": "other",
        "evidence_details": "I can identify a private scratch and the wallpaper on this phone.",
    })
    approved = client.post(f"/claims/{claim.json()['id']}/decision", headers=finder, json={"decision": "approved"})
    assert approved.status_code == 200
    from app.models.conversation import Conversation
    with TestingSessionLocal() as db:
        row = db.scalar(select(Conversation).where(Conversation.claim_id == claim.json()["id"]))
        conversation_id = row.id
    return conversation_id, finder, claimant


def upload(client, conversation_id, headers):
    return client.post(
        f"/conversations/{conversation_id}/identity-document",
        headers=headers,
        data={"document_type": "utility_bill"},
        files={"file": ("utility.pdf", io.BytesIO(b"%PDF-1.7\nprivate identity data"), "application/pdf")},
    )


def test_registration_is_independent_of_items_and_claims(client):
    response = client.post("/auth/register", json={
        "email": "independent@example.com", "display_name": "Independent Member",
        "password": "a-long-test-password",
    })
    assert response.status_code == 201
    assert response.json()["email"] == "independent@example.com"
    login = client.post("/auth/login", data={
        "username": "independent@example.com", "password": "a-long-test-password",
    })
    assert login.status_code == 200
    assert client.get("/items").status_code == 200


def test_identity_document_is_visible_only_to_uploader_and_admin(client):
    conversation_id, finder, claimant = conversation(client)
    uploaded = upload(client, conversation_id, claimant)
    assert uploaded.status_code == 201
    assert uploaded.json()["status"] == "pending"
    assert "storage_name" not in uploaded.text
    assert client.get(f"/conversations/{conversation_id}/identity-document", headers=claimant).json()["id"] == uploaded.json()["id"]
    assert client.get(f"/conversations/{conversation_id}/identity-document", headers=finder).json() is None
    assert client.get(f"/admin/identity-documents/{uploaded.json()['id']}/download", headers=finder).status_code == 403
    assert client.get(f"/admin/identity-documents", headers=claimant).status_code == 403


def test_stranger_cannot_upload_or_inspect_identity_documents(client):
    conversation_id, _, _ = conversation(client)
    stranger = account(client, "identity-stranger@example.com")
    assert upload(client, conversation_id, stranger).status_code == 403
    assert client.get(f"/conversations/{conversation_id}/identity-document", headers=stranger).status_code == 403


def test_only_admin_can_download_and_review_identity_document(client):
    conversation_id, _, claimant = conversation(client)
    uploaded = upload(client, conversation_id, claimant)
    admin_headers = account(client, "identity-admin@example.com")
    with TestingSessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == "identity-admin@example.com"))
        admin.role = "admin"
        db.commit()
    listed = client.get("/admin/identity-documents", headers=admin_headers)
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [uploaded.json()["id"]]
    download = client.get(f"/admin/identity-documents/{uploaded.json()['id']}/download", headers=admin_headers)
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF-")
    assert download.headers["cache-control"] == "private, no-store"
    assert download.headers["content-security-policy"] == "sandbox"
    reviewed = client.post(
        f"/admin/identity-documents/{uploaded.json()['id']}/review",
        headers=admin_headers, json={"decision": "rejected", "rejection_reason": "Image is not readable."},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "rejected"
    assert reviewed.json()["rejection_reason"] == "Image is not readable."


def test_identity_upload_rejects_signature_mismatch(client):
    conversation_id, _, claimant = conversation(client)
    response = client.post(
        f"/conversations/{conversation_id}/identity-document",
        headers=claimant, data={"document_type": "drivers_license"},
        files={"file": ("fake.pdf", io.BytesIO(b"not a pdf"), "application/pdf")},
    )
    assert response.status_code == 415


def test_identity_upload_is_limited_to_one_document_per_participant(client):
    conversation_id, _, claimant = conversation(client)
    assert upload(client, conversation_id, claimant).status_code == 201
    assert upload(client, conversation_id, claimant).status_code == 409
