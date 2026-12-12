"""Create missing Find-X tables and add columns introduced after the initial release."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

from app.database import Base
from app import models  # noqa: F401 - register all model tables

revision = "0001_findx_schema"
down_revision = None
branch_labels = None
depends_on = None


def _add_column_if_missing(table_name: str, column: sa.Column) -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if table_name not in inspector.get_table_names():
        return
    existing = {column_info["name"] for column_info in inspector.get_columns(table_name)}
    if column.name in existing:
        return

    if bind.dialect.name == "sqlite" and table_name == "items" and column.name == "owner_id":
        # SQLite needs a named FK constraint when rebuilding a legacy table.
        with op.batch_alter_table(table_name, recreate="always") as batch_op:
            batch_op.add_column(sa.Column("owner_id", sa.Integer(), nullable=True))
            batch_op.create_foreign_key(
                "fk_items_owner_id_users", "users", ["owner_id"], ["id"],
                ondelete="SET NULL",
            )
    else:
        op.add_column(table_name, column)


def upgrade() -> None:
    bind = op.get_bind()
    # Keep this baseline migration stable: tables introduced by later revisions
    # must be created by their own migration, not eagerly by the metadata snapshot.
    baseline_tables = [
        table for table in Base.metadata.sorted_tables
        if table.name not in {"participant_identity_documents", "success_stories"}
    ]
    Base.metadata.create_all(bind=bind, tables=baseline_tables)

    _add_column_if_missing(
        "users",
        sa.Column("role", sa.String(length=16), nullable=False, server_default="user"),
    )
    _add_column_if_missing(
        "users",
        sa.Column("in_app_notifications_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    _add_column_if_missing(
        "users",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    _add_column_if_missing(
        "items",
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    _add_column_if_missing(
        "items",
        sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    # Non-destructive baseline: existing production user data and listings are retained.
    pass
