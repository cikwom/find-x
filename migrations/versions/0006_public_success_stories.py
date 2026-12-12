"""Add mutually-consented, moderated public success stories."""

from alembic import op
import sqlalchemy as sa

revision = "0006_success_stories"
down_revision = "0005_identity_docs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "success_stories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reunion_id", sa.Integer(), sa.ForeignKey("reunions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finder_consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claimant_consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("public_title", sa.String(length=120), nullable=True),
        sa.Column("public_summary", sa.Text(), nullable=True),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("reunion_id", name="uq_success_story_reunion"),
    )
    op.create_index("ix_success_stories_reunion_id", "success_stories", ["reunion_id"])
    op.create_index("ix_success_stories_status", "success_stories", ["status"])


def downgrade() -> None:
    op.drop_index("ix_success_stories_status", table_name="success_stories")
    op.drop_index("ix_success_stories_reunion_id", table_name="success_stories")
    op.drop_table("success_stories")
