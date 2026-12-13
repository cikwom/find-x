from datetime import datetime, timezone
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_admin_user, get_current_user, get_db
from app.models.reunion import Reunion
from app.models.success_story import SuccessStory
from app.models.user import User
from app.models.audit_log import AuditLog

router = APIRouter(tags=["Public success stories"])


class ConsentUpdate(BaseModel):
    consent: bool


class ConsentStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    reunion_id: int
    finder_consented: bool
    claimant_consented: bool
    status: str


class StoryReview(BaseModel):
    decision: Literal["approved", "rejected"]
    public_title: str | None = Field(default=None, min_length=8, max_length=120)
    public_summary: str | None = Field(default=None, min_length=30, max_length=700)
    privacy_reviewed: bool = False

    @field_validator("public_title", "public_summary")
    @classmethod
    def reject_contact_and_identity_details(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        sensitive_pattern = r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|https?://|www\.|(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)(?!\d)"
        if re.search(sensitive_pattern, value, re.IGNORECASE):
            raise ValueError("Public stories cannot contain phone numbers, email addresses, or web links.")
        return value


class PublicStory(BaseModel):
    id: int
    title: str
    summary: str
    completed_at: datetime


def _participant_story(reunion_id: int, db: Session, user: User) -> tuple[Reunion, SuccessStory]:
    reunion = db.get(Reunion, reunion_id)
    if reunion is None:
        raise HTTPException(status_code=404, detail="Completed reunion not found.")
    if user.id not in (reunion.finder_id, reunion.claimant_id):
        raise HTTPException(status_code=403, detail="Only the two reunion participants can manage story consent.")
    story = db.scalar(select(SuccessStory).where(SuccessStory.reunion_id == reunion_id))
    if story is None:
        story = SuccessStory(reunion_id=reunion_id, status="pending")
        db.add(story)
        db.flush()
    return reunion, story


@router.get("/success-stories", response_model=list[PublicStory])
def public_success_stories(
    limit: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(SuccessStory, Reunion)
        .join(Reunion, Reunion.id == SuccessStory.reunion_id)
        .where(
            SuccessStory.status == "approved",
            SuccessStory.finder_consented_at.is_not(None),
            SuccessStory.claimant_consented_at.is_not(None),
            SuccessStory.public_title.is_not(None),
            SuccessStory.public_summary.is_not(None),
        )
        .order_by(Reunion.completed_at.desc(), SuccessStory.id.desc())
        .limit(limit)
    ).all()
    # Deliberately return only curated public copy and completion date. Never serialize
    # participant IDs, item details, handover location, evidence, or identity metadata.
    return [
        PublicStory(
            id=story.id,
            title=story.public_title,
            summary=story.public_summary,
            completed_at=reunion.completed_at,
        )
        for story, reunion in rows
    ]


@router.get("/reunions/{reunion_id}/story-consent", response_model=ConsentStatus)
def get_story_consent(
    reunion_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reunion = db.get(Reunion, reunion_id)
    if reunion is None:
        raise HTTPException(status_code=404, detail="Completed reunion not found.")
    if current_user.id not in (reunion.finder_id, reunion.claimant_id):
        raise HTTPException(status_code=403, detail="Only the two reunion participants can manage story consent.")
    story = db.scalar(select(SuccessStory).where(SuccessStory.reunion_id == reunion_id))
    return ConsentStatus(
        reunion_id=reunion.id,
        finder_consented=story is not None and story.finder_consented_at is not None,
        claimant_consented=story is not None and story.claimant_consented_at is not None,
        status=story.status if story is not None else "pending",
    )


@router.post("/reunions/{reunion_id}/story-consent", response_model=ConsentStatus)
def update_story_consent(
    reunion_id: int,
    payload: ConsentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reunion, story = _participant_story(reunion_id, db, current_user)
    now = datetime.now(timezone.utc)
    field = "finder_consented_at" if current_user.id == reunion.finder_id else "claimant_consented_at"
    setattr(story, field, now if payload.consent else None)

    if not payload.consent:
        # Withdrawal immediately removes the story from public results. Re-consent
        # requires a fresh admin review, preventing silent republication.
        story.status = "withdrawn"
        story.public_title = None
        story.public_summary = None
        story.reviewed_by_id = None
        story.reviewed_at = None
    elif story.finder_consented_at is not None and story.claimant_consented_at is not None:
        if story.status != "approved":
            story.status = "pending"
    else:
        story.status = "pending"

    db.commit()
    db.refresh(story)
    return ConsentStatus(
        reunion_id=reunion.id,
        finder_consented=story.finder_consented_at is not None,
        claimant_consented=story.claimant_consented_at is not None,
        status=story.status,
    )


@router.get("/admin/success-stories", response_model=list[dict])
def admin_success_stories(
    story_status: str = Query(default="pending", pattern="^(pending|approved|rejected|withdrawn)$"),
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    rows = db.execute(
        select(SuccessStory, Reunion)
        .join(Reunion, Reunion.id == SuccessStory.reunion_id)
        .where(SuccessStory.status == story_status)
        .order_by(SuccessStory.created_at.asc(), SuccessStory.id.asc())
    ).all()
    return [
        {
            "id": story.id,
            "reunion_id": reunion.id,
            "finder_consented": story.finder_consented_at is not None,
            "claimant_consented": story.claimant_consented_at is not None,
            "status": story.status,
            "item_name_for_moderation": reunion.item_name,
            "created_at": story.created_at,
        }
        for story, reunion in rows
    ]


@router.post("/admin/success-stories/{story_id}/decision", response_model=dict)
def review_success_story(
    story_id: int,
    payload: StoryReview,
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    story = db.get(SuccessStory, story_id)
    if story is None:
        raise HTTPException(status_code=404, detail="Success story not found.")
    if payload.decision == "approved":
        if story.finder_consented_at is None or story.claimant_consented_at is None:
            raise HTTPException(status_code=409, detail="Both participants must consent before publication can be approved.")
        if not payload.public_title or not payload.public_summary:
            raise HTTPException(status_code=422, detail="Provide carefully reviewed public title and summary.")
        if not payload.privacy_reviewed:
            raise HTTPException(status_code=422, detail="Confirm that the story contains no identifying or sensitive information before publishing.")
        story.public_title = payload.public_title.strip()
        story.public_summary = payload.public_summary.strip()
    else:
        story.public_title = None
        story.public_summary = None
    story.status = payload.decision
    story.reviewed_by_id = admin_user.id
    story.reviewed_at = datetime.now(timezone.utc)
    db.add(AuditLog(
        actor_id=admin_user.id,
        action=f"success_story_{payload.decision}",
        entity_type="success_story",
        entity_id=story.id,
        details=f"Curated public story moderation decision. Privacy review attested: {payload.privacy_reviewed}. No participant document or evidence content recorded.",
    ))
    db.commit()
    return {"id": story.id, "status": story.status}


