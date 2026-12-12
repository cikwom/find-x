from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SuccessStory(Base):
    __tablename__ = "success_stories"
    __table_args__ = (UniqueConstraint("reunion_id", name="uq_success_story_reunion"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    reunion_id: Mapped[int] = mapped_column(ForeignKey("reunions.id", ondelete="CASCADE"), nullable=False, index=True)
    finder_consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    claimant_consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)
    public_title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    public_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
