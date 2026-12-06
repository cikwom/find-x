from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_db as get_auth_db
from app.database import Base
from app.main import app
from app.models.user import User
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


def promote(email):
    db = TestingSessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        user.role = "admin"
        db.commit()
    finally:
        db.close()


def create_found_item(client, headers):
    response = client.post("/items", headers=headers, json={
        "name": "Black leather bag",
        "description": "A black leather bag with a brass buckle and side pocket.",
        "category": "Bags",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "found",
    })
    assert response.status_code == 201
    return response.json()["id"]


def test_admin_routes_reject_regular_users(client):
    user = account(client, "member@example.com")
    assert client.get("/admin/overview", headers=user).status_code == 403
    assert client.get("/admin/users", headers=user).status_code == 403


def test_report_review_hides_listing_and_writes_audit_log(client):
    finder = account(client, "finder@example.com")
    reporter = account(client, "reporter@example.com")
    admin = account(client, "admin@example.com")
    promote("admin@example.com")
    item_id = create_found_item(client, finder)

    report = client.post("/reports", headers=reporter, json={
        "item_id": item_id,
        "reason": "scam",
        "details": "The listing appears to request payment before an item can be collected.",
    })
    assert report.status_code == 201
    assert client.post("/reports", headers=reporter, json={
        "item_id": item_id,
        "reason": "scam",
        "details": "Submitting the same report again for this listing.",
    }).status_code == 409

    pending = client.get("/admin/reports", headers=admin)
    assert pending.status_code == 200
    assert pending.json()[0]["id"] == report.json()["id"]

    decision = client.post(
        f"/admin/reports/{report.json()['id']}/decision",
        headers=admin,
        json={"action": "hide_item", "resolution_note": "Hidden pending further investigation."},
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "actioned"
    assert client.get(f"/items/{item_id}").status_code == 404
    assert client.get("/items").json()["total"] == 0

    logs = client.get("/admin/audit-logs", headers=admin)
    assert logs.status_code == 200
    assert logs.json()[0]["action"] == "item_hidden_after_report"


def test_admin_can_restore_item_and_cannot_suspend_self(client):
    admin = account(client, "admin@example.com")
    promote("admin@example.com")
    finder = account(client, "finder@example.com")
    item_id = create_found_item(client, finder)

    hidden = client.patch(
        f"/admin/items/{item_id}/visibility",
        headers=admin,
        json={"hidden": True},
    )
    assert hidden.status_code == 200
    restored = client.patch(
        f"/admin/items/{item_id}/visibility",
        headers=admin,
        json={"hidden": False},
    )
    assert restored.status_code == 200
    assert client.get(f"/items/{item_id}").status_code == 200

    admin_id = client.get("/auth/me", headers=admin).json()["id"]
    assert client.patch(
        f"/admin/users/{admin_id}/status",
        headers=admin,
        json={"is_active": False},
    ).status_code == 409


def test_admin_can_suspend_user_and_search_without_exposing_password_hash(client):
    admin = account(client, "admin@example.com")
    promote("admin@example.com")
    member = account(client, "member@example.com")
    member_id = client.get("/auth/me", headers=member).json()["id"]

    found = client.get("/admin/users", headers=admin, params={"q": "member@"})
    assert found.status_code == 200
    assert found.json()[0]["email"] == "member@example.com"
    assert "password_hash" not in found.text

    suspended = client.patch(
        f"/admin/users/{member_id}/status",
        headers=admin,
        json={"is_active": False},
    )
    assert suspended.status_code == 200
    assert suspended.json()["is_active"] is False
    assert client.get("/auth/me", headers=member).status_code == 401


def test_users_cannot_report_their_own_listing(client):
    finder = account(client, "finder@example.com")
    item_id = create_found_item(client, finder)
    response = client.post("/reports", headers=finder, json={
        "item_id": item_id,
        "reason": "other",
        "details": "I am reporting my own listing for a test.",
    })
    assert response.status_code == 403


def test_admin_overview_counts_moderation_work(client):
    admin = account(client, "admin@example.com")
    promote("admin@example.com")
    finder = account(client, "finder@example.com")
    reporter = account(client, "reporter@example.com")
    item_id = create_found_item(client, finder)
    client.post("/reports", headers=reporter, json={
        "item_id": item_id,
        "reason": "spam",
        "details": "This listing looks like repetitive spam content.",
    })
    overview = client.get("/admin/overview", headers=admin)
    assert overview.status_code == 200
    assert overview.json()["active_items"] == 1
    assert overview.json()["pending_reports"] == 1
    assert overview.json()["active_users"] == 3
