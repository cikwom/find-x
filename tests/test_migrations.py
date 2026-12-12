from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


ROOT = Path(__file__).resolve().parents[1]


def run_upgrade(database_url: str, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")


def test_migration_creates_complete_schema_on_empty_database(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'empty.db'}"
    run_upgrade(database_url, monkeypatch)
    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {"users", "items", "claims", "claim_evidence", "conversations", "notifications",
                "reunions", "abuse_reports", "audit_logs", "email_action_tokens",
                "participant_identity_documents", "success_stories"}.issubset(tables)
        assert {"role", "created_at", "in_app_notifications_enabled", "email_verified"}.issubset(
            {column["name"] for column in inspector.get_columns("users")}
        )
        assert {"owner_id", "is_hidden"}.issubset(
            {column["name"] for column in inspector.get_columns("items")}
        )
    finally:
        engine.dispose()


def test_migration_adds_new_columns_to_existing_tables(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'legacy.db'}"
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    email VARCHAR(254) NOT NULL UNIQUE,
                    display_name VARCHAR(80) NOT NULL,
                    password_hash VARCHAR(512) NOT NULL,
                    is_active BOOLEAN NOT NULL DEFAULT 1
                )
            """)
            connection.exec_driver_sql("""
                CREATE TABLE items (
                    id INTEGER PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    description TEXT NOT NULL,
                    category VARCHAR(50) NOT NULL,
                    location VARCHAR(160) NOT NULL,
                    date_reported DATE NOT NULL,
                    item_type VARCHAR(10) NOT NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'active'
                )
            """)
        run_upgrade(database_url, monkeypatch)
        inspector = inspect(engine)
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        item_columns = {column["name"] for column in inspector.get_columns("items")}
        assert {"role", "created_at", "in_app_notifications_enabled", "email_verified"}.issubset(user_columns)
        assert {"owner_id", "is_hidden"}.issubset(item_columns)
    finally:
        engine.dispose()
