from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import app
from app.auth import get_db as get_auth_db
from app.routers.items import get_db as get_items_db

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def payload(**overrides):
    data = {
        "name": "Black leather wallet",
        "description": "Small black wallet with a silver zip and two card slots.",
        "category": "Accessories",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "found",
    }
    data.update(overrides)
    return data


def make_client():
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_auth_db] = override_get_db
    app.dependency_overrides[get_items_db] = override_get_db
    client = TestClient(app)
    registered = client.post("/auth/register", json={
        "email": "discovery@example.com",
        "display_name": "Discovery Reporter",
        "password": "a-long-test-password",
    })
    assert registered.status_code == 201
    login = client.post("/auth/login", data={
        "username": "discovery@example.com",
        "password": "a-long-test-password",
    })
    client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
    return client


def test_search_matches_category_and_location():
    client = make_client()
    try:
        client.post("/items", json=payload())
        client.post("/items", json=payload(name="Blue backpack", category="Bags", location="Garki, Abuja"))
        response = client.get("/items", params={"q": "Garki"})
        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert response.json()["items"][0]["name"] == "Blue backpack"
    finally:
        client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)


def test_date_range_and_sorting():
    client = make_client()
    try:
        today = date.today()
        client.post("/items", json=payload(name="Zebra bag", date_reported=today.isoformat()))
        client.post("/items", json=payload(name="Amber keys", date_reported=(today - timedelta(days=2)).isoformat()))
        response = client.get("/items", params={
            "date_from": (today - timedelta(days=1)).isoformat(),
            "sort_by": "name",
            "sort_order": "asc",
        })
        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert response.json()["items"][0]["name"] == "Zebra bag"
    finally:
        client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)


def test_rejects_inverted_date_range():
    client = make_client()
    try:
        response = client.get("/items", params={
            "date_from": "2026-12-06",
            "date_to": "2026-12-01",
        })
        assert response.status_code == 422
    finally:
        client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)


def test_discovery_facets_exclude_resolved_items():
    client = make_client()
    try:
        client.post("/items", json=payload())
        client.post("/items", json=payload(item_type="lost", category="Documents"))
        response = client.get("/items/facets")
        assert response.status_code == 200
        body = response.json()
        assert body["total_active"] == 2
        assert body["lost_count"] == 1
        assert body["found_count"] == 1
        assert {entry["value"] for entry in body["categories"]} == {"Accessories", "Documents"}
    finally:
        client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
