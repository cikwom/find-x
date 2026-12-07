import io
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_db
from app.database import Base
from app.main import app
from app.routers import claim_evidence as evidence_router
from app import storage
from app.routers.items import get_db as get_items_db

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_PRIVATE_DIR", tmp_path / "private")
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


def account(client, email):
    response = client.post("/auth/register", json={
        "email": email,
        "display_name": "Find-X Member",
        "password": "a-long-test-password",
    })
    assert response.status_code == 201
    login = client.post("/auth/login", data={
        "username": email,
        "password": "a-long-test-password",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def make_claim(client):
    finder = account(client, "finder-evidence@example.com")
    item = client.post("/items", headers=finder, json={
        "name": "Black leather wallet",
        "description": "A black leather wallet reported found near a bus stop.",
        "category": "Accessories",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "found",
    })
    assert item.status_code == 201

    claimant = account(client, "claimant-evidence@example.com")
    claim = client.post("/claims", headers=claimant, json={
        "item_id": item.json()["id"],
        "evidence_type": "receipt",
        "evidence_details": "I can provide a dated purchase receipt and describe a private mark.",
    })
    assert claim.status_code == 201
    return item.json()["id"], claim.json()["id"], finder, claimant


def test_finder_can_review_only_claims_on_their_found_items(client):
    _, claim_id, finder, claimant = make_claim(client)
    review = client.get("/claims/review", headers=finder)
    assert review.status_code == 200
    assert [claim["id"] for claim in review.json()] == [claim_id]
    assert client.get("/claims/review", headers=claimant).json() == []

    other_finder = account(client, "other-finder@example.com")
    assert client.get("/claims/review", headers=other_finder).json() == []


def test_claimant_uploads_private_pdf_and_finder_can_review(client):
    item_id, claim_id, finder, claimant = make_claim(client)
    content = b"%PDF-1.4\nPrivate receipt reference: FINDX-SECRET-92\n%%EOF"
    upload = client.post(
        f"/claims/{claim_id}/evidence",
        headers=claimant,
        files={"file": ("purchase-receipt.pdf", io.BytesIO(content), "application/pdf")},
    )
    assert upload.status_code == 201
    evidence = upload.json()
    assert evidence["original_name"] == "purchase-receipt.pdf"
    assert evidence["size_bytes"] == len(content)
    assert "FINDX-SECRET-92" not in upload.text

    claimant_list = client.get(f"/claims/{claim_id}/evidence", headers=claimant)
    finder_list = client.get(f"/claims/{claim_id}/evidence", headers=finder)
    assert claimant_list.status_code == 200
    assert finder_list.status_code == 200
    assert len(claimant_list.json()) == 1
    assert claimant_list.json()[0]["download_url"] == evidence["download_url"]

    download = client.get(evidence["download_url"], headers=finder)
    assert download.status_code == 200
    assert download.content == content
    assert download.headers["cache-control"] == "private, no-store"
    assert download.headers["x-content-type-options"] == "nosniff"

    public_item = client.get(f"/items/{item_id}")
    assert public_item.status_code == 200
    assert "FINDX-SECRET-92" not in public_item.text
    assert "purchase-receipt.pdf" not in public_item.text


def test_unrelated_user_cannot_list_or_download_claim_evidence(client):
    _, claim_id, _, claimant = make_claim(client)
    upload = client.post(
        f"/claims/{claim_id}/evidence",
        headers=claimant,
        files={"file": ("receipt.pdf", io.BytesIO(b"%PDF-1.7\nprivate"), "application/pdf")},
    )
    assert upload.status_code == 201

    stranger = account(client, "stranger-evidence@example.com")
    assert client.get(f"/claims/{claim_id}/evidence", headers=stranger).status_code == 403
    assert client.get(upload.json()["download_url"], headers=stranger).status_code == 403


def test_only_claimant_can_upload_evidence(client):
    _, claim_id, finder, _ = make_claim(client)
    response = client.post(
        f"/claims/{claim_id}/evidence",
        headers=finder,
        files={"file": ("receipt.pdf", io.BytesIO(b"%PDF-1.4\nprivate"), "application/pdf")},
    )
    assert response.status_code == 403


def test_evidence_rejects_mime_signature_mismatch(client):
    _, claim_id, _, claimant = make_claim(client)
    response = client.post(
        f"/claims/{claim_id}/evidence",
        headers=claimant,
        files={"file": ("fake.pdf", io.BytesIO(b"not a pdf"), "application/pdf")},
    )
    assert response.status_code == 415


def test_evidence_rejects_unsupported_file_types(client):
    _, claim_id, _, claimant = make_claim(client)
    response = client.post(
        f"/claims/{claim_id}/evidence",
        headers=claimant,
        files={"file": ("active.svg", io.BytesIO(b"<svg/>"), "image/svg+xml")},
    )
    assert response.status_code == 415


def test_evidence_is_only_uploadable_while_claim_is_pending(client):
    _, claim_id, finder, claimant = make_claim(client)
    decision = client.post(
        f"/claims/{claim_id}/decision",
        headers=finder,
        json={"decision": "rejected"},
    )
    assert decision.status_code == 200
    response = client.post(
        f"/claims/{claim_id}/evidence",
        headers=claimant,
        files={"file": ("receipt.pdf", io.BytesIO(b"%PDF-1.4\nprivate"), "application/pdf")},
    )
    assert response.status_code == 409
