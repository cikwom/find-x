"""Add private participant identity document records."""

from alembic import op
import sqlalchemy as sa

revision = "0005_participant_identity_documents"
down_revision = "0004_owner_handover_consent"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "participant_identity_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("storage_name", sa.String(255), nullable=False, unique=True),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("document_type", sa.String(32), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.String(500), nullable=True),
        sa.UniqueConstraint("conversation_id", "user_id", name="uq_identity_conversation_user"),
    )
    op.create_index("ix_participant_identity_documents_conversation_id", "participant_identity_documents", ["conversation_id"])
    op.create_index("ix_participant_identity_documents_user_id", "participant_identity_documents", ["user_id"])
    op.create_index("ix_participant_identity_documents_status", "participant_identity_documents", ["status"])


def downgrade() -> None:
    op.drop_index("ix_participant_identity_documents_status", table_name="participant_identity_documents")
    op.drop_index("ix_participant_identity_documents_user_id", table_name="participant_identity_documents")
    op.drop_index("ix_participant_identity_documents_conversation_id", table_name="participant_identity_documents")
    op.drop_table("participant_identity_documents")
