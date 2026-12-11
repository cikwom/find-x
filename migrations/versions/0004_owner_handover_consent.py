"""Require the claimant's explicit safety consent before handover."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004_owner_handover_consent"
down_revision = "0003_email_action_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("conversations")}
    if "owner_approved" not in columns:
        op.add_column(
            "conversations",
            sa.Column("owner_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    if "owner_approved_at" not in columns:
        op.add_column(
            "conversations",
            sa.Column("owner_approved_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("conversations")}
    if "owner_approved_at" in columns:
        op.drop_column("conversations", "owner_approved_at")
    if "owner_approved" in columns:
        op.drop_column("conversations", "owner_approved")
