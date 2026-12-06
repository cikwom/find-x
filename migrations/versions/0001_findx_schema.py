"""Create missing Find-X tables and add columns introduced after the initial release.

This baseline is safe for both an empty database and an existing create_all-based
installation: missing tables are created from current metadata, while missing
columns on existing users/items tables are added conditionally.
"""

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
    inspector = inspect(op.get_bind())
    if table_name not in inspector.get_table_names():
        return
    existing = {column_info["name"] for column_info in inspector.get_columns(table_name)}
    if column.name not in existing:
        op.add_column(table_name, column)


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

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
    # Deliberately non-destructive: this migration may be applied as a baseline
    # to an existing database containing user data and production listings.
    pass
