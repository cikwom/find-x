import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.database import normalize_database_url


POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="TEST_POSTGRES_URL is only configured in PostgreSQL integration CI",
)


def test_postgresql_migrations_and_data_persist_across_connections():
    database_url = normalize_database_url(POSTGRES_URL)
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

    # Run the actual project migrations against the PostgreSQL service.
    previous_database_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = POSTGRES_URL
    try:
        command.upgrade(config, "head")
    finally:
        if previous_database_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous_database_url

    first_engine = create_engine(database_url, pool_pre_ping=True)
    probe_table = f"findx_persistence_{uuid4().hex}"
    try:
        assert "users" in inspect(first_engine).get_table_names()
        assert "items" in inspect(first_engine).get_table_names()
        with first_engine.begin() as connection:
            connection.execute(text(
                f'CREATE TABLE "{probe_table}" (id INTEGER PRIMARY KEY, value TEXT NOT NULL)'
            ))
            connection.execute(
                text(f'INSERT INTO "{probe_table}" (id, value) VALUES (1, :value)'),
                {"value": "persisted-after-reconnect"},
            )
    finally:
        first_engine.dispose()

    # A fresh engine simulates a new backend process/connection pool.
    second_engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with second_engine.connect() as connection:
            result = connection.execute(
                text(f'SELECT value FROM "{probe_table}" WHERE id = 1')
            ).scalar_one()
            assert result == "persisted-after-reconnect"
    finally:
        with second_engine.begin() as connection:
            connection.execute(text(f'DROP TABLE IF EXISTS "{probe_table}"'))
        second_engine.dispose()
