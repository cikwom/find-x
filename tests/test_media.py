from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import app
from app.routers.items import get_db as get_items_db
from app.routers.media import get_db as get_media_db
from app.routers import media as media_router

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(media_router, "UPLOAD_DIR", tmp_path)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_items_db] = override_get_db
    app.dependency_overrides[get_media_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def create_item(client):
    response = client.post("/items", json={
        "name": "Black wallet",
        "description": "A black leather wallet with a silver zip.",
        "category": "Accessories",
        "location": "Wuse 2, Abuja",
        "date_reported": date.today().isoformat(),
        "item_type": "found",
    })
    return response.json()["id"]


def test_upload_valid_jpeg(client):
    item_id = create_item(client)
    content = b"\xff\xd8\xff" + b"test-image-data"
    response = client.post(
        f"/items/{item_id}/media",
        files={"file": ("wallet.jpg", content, "image/jpeg")},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["item_id"] == item_id
    assert body["content_type"] == "image/jpeg"
    assert body["size_bytes"] == len(content)
    assert (media_router.UPLOAD_DIR / body["url"].split("/")[-1]).exists()


def test_rejects_unsupported_media_type(client):
    item_id = create_item(client)
    response = client.post(
        f"/items/{item_id}/media",
        files={"file": ("script.svg", b"<svg/>", "image/svg+xml")},
    )
    assert response.status_code == 415


def test_rejects_mismatched_file_signature(client):
    item_id = create_item(client)
    response = client.post(
        f"/items/{item_id}/media",
        files={"file": ("fake.jpg", b"not-an-image", "image/jpeg")},
    )
    assert response.status_code == 415


def test_rejects_missing_item(client):
    response = client.post(
        "/items/999/media",
        files={"file": ("photo.jpg", b"\xff\xd8\xffdata", "image/jpeg")},
    )
    assert response.status_code == 404


def test_rejects_oversized_image(client):
    item_id = create_item(client)
    content = b"\xff\xd8\xff" + b"x" * (media_router.MAX_IMAGE_BYTES)
    response = client.post(
        f"/items/{item_id}/media",
        files={"file": ("large.jpg", content, "image/jpeg")},
    )
    assert response.status_code == 413
