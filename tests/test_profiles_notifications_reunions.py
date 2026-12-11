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
    registered = client.post("/auth/register", json={
        "email": email,
        "display_name": email.split("@")[0].title(),
        "password": "a-long-test-password",
    })
    assert registered.status_code == 201
    login = client.post("/auth/login", data={
        "username": email,
        "password": "a-long-test-password",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def setup_claim(client):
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
    claim = client.post("/claims", headers=claimant, json={
        "item_id": item.json()["id"],
        "evidence_type": "distinctive_features",
        "evidence_details": "A tiny engraving inside the clasp reads A7K.",
    })
    assert claim.status_code == 201
    return finder, claimant, item.json()["id"], claim.json()["id"]


def approve_claim(client, finder, claim_id):
    response = client.post(
        f"/claims/{claim_id}/decision",
        headers=finder,
        json={"decision": "approved"},
    )
    assert response.status_code == 200
    return client.get("/conversations", headers=finder).json()[0]["id"]


def complete_handover(client, finder, claimant, item_id, conversation_id):
    consent = client.post(
        f"/conversations/{conversation_id}/owner-consent",
        headers=claimant,
        json={"evidence_reviewed": True, "safety_acknowledged": True, "public_meeting_agreed": True},
    )
    assert consent.status_code == 200
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    proposal = client.put(
        f"/conversations/{conversation_id}/handover",
        headers=finder,
        json={"handover_location": "Public reception, Abuja City Gate", "handover_at": future},
    )
    assert proposal.status_code == 200
    assert client.post(
        f"/conversations/{conversation_id}/handover/confirm", headers=claimant
    ).json()["completed"] is False
    completed = client.post(
        f"/conversations/{conversation_id}/handover/confirm", headers=finder
    )
    assert completed.status_code == 200
    assert completed.json()["completed"] is True
    assert client.get(f"/items/{item_id}").status_code == 404


def test_user_can_update_profile_and_notification_preference(client):
    headers = account(client, "profile@example.com")
    updated = client.patch("/auth/me", headers=headers, json={
        "display_name": "Updated Profile",
        "in_app_notifications_enabled": False,
    })
    assert updated.status_code == 200
    assert updated.json()["display_name"] == "Updated Profile"
    assert updated.json()["in_app_notifications_enabled"] is False
    assert client.get("/auth/me", headers=headers).json()["display_name"] == "Updated Profile"
    assert client.patch("/auth/me", headers=headers, json={}).status_code == 422


def test_claim_and_message_notifications_are_private_and_readable(client):
    finder, claimant, _, claim_id = setup_claim(client)
    conversation_id = approve_claim(client, finder, claim_id)

    claimant_notifications = client.get("/notifications/me", headers=claimant)
    assert claimant_notifications.status_code == 200
    body = claimant_notifications.json()
    assert body["unread_count"] == 1
    assert body["items"][0]["kind"] == "claim_approved"

    sent = client.post(
        f"/conversations/{conversation_id}/messages",
        headers=finder,
        json={"body": "I am available to arrange a safe collection."},
    )
    assert sent.status_code == 201
    notifications = client.get("/notifications/me", headers=claimant).json()
    assert notifications["unread_count"] == 2
    assert {n["kind"] for n in notifications["items"]} == {"claim_approved", "new_message"}

    outsider = account(client, "outsider@example.com")
    assert client.get("/notifications/me", headers=outsider).json()["items"] == []
    notification_id = notifications["items"][0]["id"]
    marked = client.post(f"/notifications/{notification_id}/read", headers=claimant)
    assert marked.status_code == 200
    assert marked.json()["is_read"] is True
    assert client.post("/notifications/read-all", headers=claimant).json()["updated"] == 1
    assert client.get("/notifications/me", headers=claimant).json()["unread_count"] == 0


def test_notification_preference_is_respected(client):
    finder, claimant, _, claim_id = setup_claim(client)
    changed = client.patch("/auth/me", headers=claimant, json={
        "in_app_notifications_enabled": False,
    })
    assert changed.status_code == 200
    approve_claim(client, finder, claim_id)
    assert client.get("/notifications/me", headers=claimant).json()["items"] == []


def test_successful_reunion_is_recorded_for_both_participants(client):
    finder, claimant, item_id, claim_id = setup_claim(client)
    conversation_id = approve_claim(client, finder, claim_id)
    complete_handover(client, finder, claimant, item_id, conversation_id)

    claimant_reunions = client.get("/reunions/me", headers=claimant)
    finder_reunions = client.get("/reunions/me", headers=finder)
    assert claimant_reunions.status_code == 200
    assert finder_reunions.status_code == 200
    assert len(claimant_reunions.json()) == 1
    assert claimant_reunions.json()[0]["item_name"] == "Silver wristwatch"
    assert len(finder_reunions.json()) == 1

    claimant_kinds = {
        entry["kind"] for entry in client.get("/notifications/me", headers=claimant).json()["items"]
    }
    finder_kinds = {
        entry["kind"] for entry in client.get("/notifications/me", headers=finder).json()["items"]
    }
    assert "reunion_completed" in claimant_kinds
    assert "reunion_completed" in finder_kinds

    outsider = account(client, "unrelated@example.com")
    assert client.get("/reunions/me", headers=outsider).json() == []


def test_owner_must_explicitly_approve_safety_checks_before_handover(client):
    finder, claimant, _, claim_id = setup_claim(client)
    conversation_id = approve_claim(client, finder, claim_id)

    proposal = client.put(
        f"/conversations/{conversation_id}/handover",
        headers=finder,
        json={
            "handover_location": "Public reception, Abuja City Gate",
            "handover_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        },
    )
    assert proposal.status_code == 409
    assert "owner" in proposal.json()["detail"].lower()

    denied = client.post(
        f"/conversations/{conversation_id}/owner-consent",
        headers=claimant,
        json={"evidence_reviewed": True, "safety_acknowledged": True, "public_meeting_agreed": False},
    )
    assert denied.status_code == 422

    not_owner = client.post(
        f"/conversations/{conversation_id}/owner-consent",
        headers=finder,
        json={"evidence_reviewed": True, "safety_acknowledged": True, "public_meeting_agreed": True},
    )
    assert not_owner.status_code == 403

    approved = client.post(
        f"/conversations/{conversation_id}/owner-consent",
        headers=claimant,
        json={"evidence_reviewed": True, "safety_acknowledged": True, "public_meeting_agreed": True},
    )
    assert approved.status_code == 200
    assert approved.json()["owner_approved"] is True
    assert approved.json()["owner_approved_at"] is not None

    proposal = client.put(
        f"/conversations/{conversation_id}/handover",
        headers=finder,
        json={
            "handover_location": "Public reception, Abuja City Gate",
            "handover_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        },
    )
    assert proposal.status_code == 200
