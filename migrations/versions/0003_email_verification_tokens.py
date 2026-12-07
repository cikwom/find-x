"""Add email verification and password reset tokens."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_email_action_tokens"
down_revision = "0002_claim_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "email_verified" not in {column["name"] for column in inspector.get_columns("users")}:
        op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.true()))
    if "email_action_tokens" not in inspector.get_table_names():
        op.create_table(
            "email_action_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("purpose", sa.String(length=24), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_email_action_tokens_user_id", "email_action_tokens", ["user_id"])
        op.create_index("ix_email_action_tokens_purpose", "email_action_tokens", ["purpose"])
        op.create_index("ix_email_action_tokens_user_purpose", "email_action_tokens", ["user_id", "purpose"])


def downgrade() -> None:
    bind = op.get_bind()
    if "email_action_tokens" in inspect(bind).get_table_names():
        op.drop_index("ix_email_action_tokens_user_purpose", table_name="email_action_tokens")
        op.drop_index("ix_email_action_tokens_purpose", table_name="email_action_tokens")
        op.drop_index("ix_email_action_tokens_user_id", table_name="email_action_tokens")
        op.drop_table("email_action_tokens")
    if "email_verified" in {column["name"] for column in inspect(bind).get_columns("users")}:
        op.drop_column("users", "email_verified")
