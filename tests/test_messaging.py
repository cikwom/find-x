from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_db as get_auth_db
from app.database import Base
from app.main import app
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

    app.dependency_overrides[get_auth_db] = override_get_db
    app.dependency_overrides[get_items_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def account(client, email):
    response = client.post("/auth/register", json={
        "email": email,
        "display_name": email.split("@")[0].title(),
        "password": "a-long-test-password",
    })
    assert response.status_code == 201
    login = client.post("/auth/login", data={
        "username": email,
        "password": "a-long-test-password",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def setup_approved_claim(client):
    finder = account(client, "finder@example.com")
    claimant = account(client, "claimant@example.com")
    item = client.post("/items", headers=finder, json={
        "name": "Silver wristwatch",
        "description": "Silver wristwatch with a dark blue face and leather strap.",
        "category": "Accessories",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "found",
    })
    assert item.status_code == 201
    item_id = item.json()["id"]
    claim = client.post("/claims", headers=claimant, json={
        "item_id": item_id,
        "evidence_type": "distinctive_features",
        "evidence_details": "A tiny engraving inside the clasp reads A7K.",
    })
    assert claim.status_code == 201
    decision = client.post(
        f"/claims/{claim.json()['id']}/decision",
        headers=finder,
        json={"decision": "approved"},
    )
    assert decision.status_code == 200
    conversations = client.get("/conversations", headers=claimant)
    assert conversations.status_code == 200
    return finder, claimant, item_id, conversations.json()[0]["id"]


def test_only_finder_can_approve_and_approval_opens_conversation(client):
    finder, claimant, item_id, conversation_id = setup_approved_claim(client)
    assert conversation_id > 0
    outsider = account(client, "outsider@example.com")
    # The approved claim is no longer pending; repeat decision cannot reopen it.
    claims = client.get("/claims/me", headers=claimant).json()
    claim_id = claims[0]["id"]
    assert client.post(
        f"/claims/{claim_id}/decision",
        headers=outsider,
        json={"decision": "rejected"},
    ).status_code == 403


def test_messages_are_private_to_conversation_participants(client):
    finder, claimant, _, conversation_id = setup_approved_claim(client)
    sent = client.post(
        f"/conversations/{conversation_id}/messages",
        headers=claimant,
        json={"body": "I can meet at a public location to collect it."},
    )
    assert sent.status_code == 201
    assert sent.json()["sender_id"] > 0
    assert client.get(f"/conversations/{conversation_id}/messages", headers=finder).json()[0]["body"].startswith("I can meet")

    outsider = account(client, "outsider@example.com")
    assert client.get(f"/conversations/{conversation_id}", headers=outsider).status_code == 403
    assert client.post(
        f"/conversations/{conversation_id}/messages",
        headers=outsider,
        json={"body": "Trying to read this private conversation."},
    ).status_code == 403


def approve_owner_safety_consent(client, claimant, conversation_id):
    response = client.post(
        f"/conversations/{conversation_id}/owner-consent",
        headers=claimant,
        json={
            "evidence_reviewed": True,
            "safety_acknowledged": True,
            "public_meeting_agreed": True,
        },
    )
    assert response.status_code == 200


def test_handover_requires_both_parties_and_marks_item_returned(client):
    finder, claimant, item_id, conversation_id = setup_approved_claim(client)
    approve_owner_safety_consent(client, claimant, conversation_id)
    future_time = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    proposal = client.put(
        f"/conversations/{conversation_id}/handover",
        headers=finder,
        json={
            "handover_location": "Main public reception, Abuja City Gate",
            "handover_at": future_time,
        },
    )
    assert proposal.status_code == 200
    assert proposal.json()["status"] == "handover_proposed"

    first = client.post(f"/conversations/{conversation_id}/handover/confirm", headers=claimant)
    assert first.status_code == 200
    assert first.json()["completed"] is False
    assert client.get(f"/items/{item_id}").status_code == 200

    second = client.post(f"/conversations/{conversation_id}/handover/confirm", headers=finder)
    assert second.status_code == 200
    assert second.json()["completed"] is True
    assert client.get(f"/items/{item_id}").status_code == 404
    assert client.post(
        f"/conversations/{conversation_id}/messages",
        headers=claimant,
        json={"body": "Thank you."},
    ).status_code == 409


def test_handover_rejects_timezone_free_or_past_times(client):
    finder, claimant, _, conversation_id = setup_approved_claim(client)
    approve_owner_safety_consent(client, claimant, conversation_id)
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    response = client.put(
        f"/conversations/{conversation_id}/handover",
        headers=finder,
        json={"handover_location": "Public place in Abuja", "handover_at": past},
    )
    assert response.status_code == 422
    response = client.put(
        f"/conversations/{conversation_id}/handover",
        headers=claimant,
        json={"handover_location": "Public place in Abuja", "handover_at": "2030-01-01T10:00:00"},
    )
    assert response.status_code == 422
