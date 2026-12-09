import pytest
from sqlalchemy.engine import make_url

from app.database import normalize_database_url


@pytest.mark.parametrize(
    "database_url",
    [
        "postgres://findx:secret@db.example.test/findx",
        "postgresql://findx:secret@db.example.test/findx?sslmode=require",
    ],
)
def test_provider_postgres_urls_use_psycopg3(database_url):
    normalized = normalize_database_url(database_url)

    assert make_url(normalized).drivername == "postgresql+psycopg"
    assert make_url(normalized).username == "findx"
    assert make_url(normalized).password == "secret"


def test_explicit_psycopg3_url_is_unchanged():
    database_url = "postgresql+psycopg://findx:secret@db.example.test/findx"

    assert normalize_database_url(database_url) == database_url


def test_sqlite_development_url_is_unchanged():
    database_url = "sqlite:///./foundx.db"

    assert normalize_database_url(database_url) == database_url
