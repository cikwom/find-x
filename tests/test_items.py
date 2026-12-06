from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import app
from app.routers.items import get_db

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
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def payload(**overrides):
    data = {
        "name": "Black leather wallet",
        "description": "Small black wallet with a silver zip and two card slots.",
        "category": "Accessories",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "lost",
    }
    data.update(overrides)
    return data


def test_create_lost_item(client):
    response = client.post("/items", json=payload())
    assert response.status_code == 201
    assert response.json()["item_type"] == "lost"
    assert response.json()["status"] == "active"


def test_create_found_item(client):
    response = client.post("/items", json=payload(item_type="found"))
    assert response.status_code == 201
    assert response.json()["item_type"] == "found"


@pytest.mark.parametrize("item_type", ["missing", "stolen", ""])
def test_rejects_invalid_item_type(client, item_type):
    response = client.post("/items", json=payload(item_type=item_type))
    assert response.status_code == 422


@pytest.mark.parametrize("field,value", [
    ("name", " "),
    ("description", "too short"),
    ("category", " "),
    ("location", " "),
])
def test_rejects_blank_or_short_required_fields(client, field, value):
    response = client.post("/items", json=payload(**{field: value}))
    assert response.status_code == 422


def test_list_filters_by_type_and_search(client):
    client.post("/items", json=payload())
    client.post("/items", json=payload(name="Blue travel bag", item_type="found"))
    response = client.get("/items", params={"item_type": "found", "q": "travel"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Blue travel bag"


def test_get_item_details(client):
    created = client.post("/items", json=payload()).json()
    response = client.get(f"/items/{created['id']}")
    assert response.status_code == 200
    assert response.json()["name"] == "Black leather wallet"


def test_missing_item_returns_404(client):
    assert client.get("/items/999").status_code == 404


def test_pagination_is_bounded(client):
    response = client.get("/items", params={"limit": 101})
    assert response.status_code == 422
