from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_db as get_auth_db
from app.database import Base
from app.main import app
from app.routers.items import get_db as get_items_db
from app.routers.media import get_db as get_media_db
from app.routers.legacy_media import get_db as get_legacy_media_db
from app.routers import media as media_router
from app import storage

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(storage, "LOCAL_PUBLIC_DIR", tmp_path)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_auth_db] = override_get_db
    app.dependency_overrides[get_items_db] = override_get_db
    app.dependency_overrides[get_media_db] = override_get_db
    app.dependency_overrides[get_legacy_media_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.post("/auth/register", json={
            "email": "media-owner@example.com",
            "display_name": "Media Owner",
            "password": "a-long-test-password",
        })
        login = test_client.post("/auth/login", data={
            "username": "media-owner@example.com",
            "password": "a-long-test-password",
        })
        test_client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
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
    assert response.status_code == 201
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
    assert (storage.LOCAL_PUBLIC_DIR / next(storage.LOCAL_PUBLIC_DIR.iterdir()).name).exists()
    downloaded = client.get(body["url"])
    assert downloaded.status_code == 200
    assert downloaded.content == content
    legacy_url = f"/uploads/{next(storage.LOCAL_PUBLIC_DIR.iterdir()).name}"
    assert client.get(legacy_url).content == content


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


def test_another_account_cannot_upload_to_listing(client):
    item_id = create_item(client)
    client.post("/auth/register", json={
        "email": "other-media@example.com",
        "display_name": "Other User",
        "password": "another-long-password",
    })
    login = client.post("/auth/login", data={
        "username": "other-media@example.com",
        "password": "another-long-password",
    })
    response = client.post(
        f"/items/{item_id}/media",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        files={"file": ("wallet.jpg", b"\xff\xd8\xffdata", "image/jpeg")},
    )
    assert response.status_code == 403
