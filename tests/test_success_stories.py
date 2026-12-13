from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_db as get_auth_db
from app.database import Base
from app.main import app
from app.routers.items import get_db as get_items_db
from app.models.user import User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def account(client, email):
    response = client.post("/auth/register", json={
        "email": email, "display_name": email.split("@")[0],
        "password": "a-long-test-password",
    })
    assert response.status_code == 201
    login = client.post("/auth/login", data={"username": email, "password": "a-long-test-password"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def make_reunion(client):
    finder = account(client, "story-finder@example.com")
    claimant = account(client, "story-claimant@example.com")
    item = client.post("/items", headers=finder, json={
        "name": "Silver wristwatch",
        "description": "Silver wristwatch with a dark blue face and leather strap.",
        "category": "Accessories", "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(), "item_type": "found",
    })
    assert item.status_code == 201
    claim = client.post("/claims", headers=claimant, json={
        "item_id": item.json()["id"], "evidence_type": "distinctive_features",
        "evidence_details": "A tiny engraving inside the clasp reads A7K.",
    })
    assert claim.status_code == 201
    decision = client.post(f"/claims/{claim.json()['id']}/decision", headers=finder, json={"decision": "approved"})
    assert decision.status_code == 200
    conversation_id = client.get("/conversations", headers=finder).json()[0]["id"]
    consent = client.post(f"/conversations/{conversation_id}/owner-consent", headers=claimant, json={
        "evidence_reviewed": True, "safety_acknowledged": True, "public_meeting_agreed": True,
    })
    assert consent.status_code == 200
    proposal = client.put(f"/conversations/{conversation_id}/handover", headers=finder, json={
        "handover_location": "Private exact handover location must never be public",
        "handover_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
    })
    assert proposal.status_code == 200
    client.post(f"/conversations/{conversation_id}/handover/confirm", headers=claimant)
    completed = client.post(f"/conversations/{conversation_id}/handover/confirm", headers=finder)
    assert completed.json()["completed"] is True
    reunion_id = client.get("/reunions/me", headers=finder).json()[0]["id"]
    return finder, claimant, reunion_id


def test_story_requires_both_consents_and_admin_approval_and_hides_on_withdrawal():
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_auth_db] = override_get_db
    app.dependency_overrides[get_items_db] = override_get_db
    try:
        with TestClient(app) as client:
            finder, claimant, reunion_id = make_reunion(client)
            assert client.get("/success-stories").json() == []

            first = client.post(f"/reunions/{reunion_id}/story-consent", headers=finder, json={"consent": True})
            assert first.status_code == 200
            assert first.json()["finder_consented"] is True
            assert first.json()["claimant_consented"] is False
            assert client.get("/success-stories").json() == []

            second = client.post(f"/reunions/{reunion_id}/story-consent", headers=claimant, json={"consent": True})
            assert second.status_code == 200
            assert second.json()["status"] == "pending"
            assert client.get("/success-stories").json() == []

            outsider = account(client, "story-outsider@example.com")
            denied = client.post(f"/reunions/{reunion_id}/story-consent", headers=outsider, json={"consent": True})
            assert denied.status_code == 403

            admin = account(client, "story-admin@example.com")
            with TestingSessionLocal() as db:
                admin_user = db.scalar(select(User).where(User.email == "story-admin@example.com"))
                admin_user.role = "admin"
                db.commit()

            pending = client.get("/admin/success-stories", headers=admin)
            assert pending.status_code == 200
            story_id = pending.json()[0]["id"]
            unsafe_copy = client.post(f"/admin/success-stories/{story_id}/decision", headers=admin, json={
                "decision": "approved",
                "public_title": "A watch finds its way home",
                "public_summary": "This story includes a link https://example.com that must not be public.",
                "privacy_reviewed": True,
            })
            assert unsafe_copy.status_code == 422
            for unsafe_summary in ("Reach user" + chr(64) + "example.test", "Call " + "080" + "1234" + "5678"):
                contact_copy = client.post(f"/admin/success-stories/{story_id}/decision", headers=admin, json={
                    "decision": "approved",
                    "public_title": "A watch finds its way home",
                    "public_summary": unsafe_summary,
                    "privacy_reviewed": True,
                })
                assert contact_copy.status_code == 422
            missing_attestation = client.post(f"/admin/success-stories/{story_id}/decision", headers=admin, json={
                "decision": "approved",
                "public_title": "A watch finds its way home",
                "public_summary": "Two community members completed a safe return through Find-X. Both chose to share this anonymous story.",
            })
            assert missing_attestation.status_code == 422
            approved = client.post(f"/admin/success-stories/{story_id}/decision", headers=admin, json={
                "decision": "approved",
                "public_title": "A watch finds its way home",
                "public_summary": "Two community members completed a safe return through Find-X. Both chose to share this anonymous story.",
                "privacy_reviewed": True,
            })
            assert approved.status_code == 200
            public = client.get("/success-stories")
            assert public.status_code == 200
            assert len(public.json()) == 1
            assert set(public.json()[0]) == {"id", "title", "summary", "completed_at"}
            serialized = str(public.json())
            assert "story-finder" not in serialized
            assert "story-claimant" not in serialized
            assert "Wuse 2" not in serialized
            assert "Private exact handover location" not in serialized
            assert "Silver wristwatch" not in serialized

            withdrawn = client.post(f"/reunions/{reunion_id}/story-consent", headers=claimant, json={"consent": False})
            assert withdrawn.status_code == 200
            assert withdrawn.json()["status"] == "withdrawn"
            assert client.get("/success-stories").json() == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)


def test_admin_cannot_approve_without_mutual_consent():
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_auth_db] = override_get_db
    app.dependency_overrides[get_items_db] = override_get_db
    try:
        with TestClient(app) as client:
            finder, claimant, reunion_id = make_reunion(client)
            client.post(f"/reunions/{reunion_id}/story-consent", headers=finder, json={"consent": True})
            admin = account(client, "story-admin2@example.com")
            with TestingSessionLocal() as db:
                admin_user = db.scalar(select(User).where(User.email == "story-admin2@example.com"))
                admin_user.role = "admin"
                db.commit()
            story_id = client.get("/admin/success-stories", headers=admin).json()[0]["id"]
            response = client.post(f"/admin/success-stories/{story_id}/decision", headers=admin, json={
                "decision": "approved",
                "public_title": "A returned item brings joy",
                "public_summary": "A community member safely returned an item to its rightful owner through Find-X.",
                "privacy_reviewed": True,
            })
            assert response.status_code == 409
            assert client.get("/success-stories").json() == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
