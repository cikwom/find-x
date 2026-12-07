from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.models.claim import Claim
from app.models.conversation import Conversation
from app.models.item import Item
from app.models.user import User
from app.notifications import create_notification
from app.schemas import ClaimCreate, ClaimDecision, ClaimRead

router = APIRouter(prefix="/claims", tags=["Private ownership claims"])


@router.post("", response_model=ClaimRead, status_code=status.HTTP_201_CREATED)
def create_claim(
    payload: ClaimCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.get(Item, payload.item_id)
    if item is None or item.status != "active" or item.is_hidden:
        raise HTTPException(status_code=404, detail="Active item listing not found.")
    if item.item_type != "found" or item.owner_id is None:
        raise HTTPException(
            status_code=409,
            detail="This found listing is not linked to a finder who can review claims.",
        )
    if item.owner_id == current_user.id:
        raise HTTPException(status_code=403, detail="You cannot claim an item you reported.")

    existing = db.scalar(select(Claim).where(
        Claim.item_id == payload.item_id,
        Claim.claimant_id == current_user.id,
    ))
    if existing:
        raise HTTPException(status_code=409, detail="You have already submitted a claim for this item.")

    claim = Claim(
        item_id=payload.item_id,
        claimant_id=current_user.id,
        evidence_type=payload.evidence_type,
        evidence_details=payload.evidence_details,
        status="pending",
    )
    db.add(claim)
    create_notification(
        db=db,
        user_id=item.owner_id,
        kind="claim_received",
        title="New ownership claim",
        body=f"A member submitted an ownership claim for {item.name}. Review the private evidence in your account.",
        item_id=item.id,
    )
    db.commit()
    db.refresh(claim)
    return claim


@router.get("/me", response_model=list[ClaimRead])
def my_claims(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list(db.scalars(
        select(Claim).where(Claim.claimant_id == current_user.id)
        .order_by(Claim.created_at.desc(), Claim.id.desc())
    ))


@router.get("/review", response_model=list[ClaimRead])
def claims_to_review(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list(db.scalars(
        select(Claim)
        .join(Item, Claim.item_id == Item.id)
        .where(Item.owner_id == current_user.id, Claim.status == "pending")
        .order_by(Claim.created_at.desc(), Claim.id.desc())
    ))


@router.post("/{claim_id}/decision", response_model=ClaimRead)
def decide_claim(
    claim_id: int,
    payload: ClaimDecision,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    item = db.get(Item, claim.item_id)
    if item is None or item.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the listing's finder can review this claim.")
    if claim.status != "pending":
        raise HTTPException(status_code=409, detail="This claim has already been reviewed.")

    claim.status = payload.decision
    conversation_id = None
    if payload.decision == "approved":
        conversation = db.scalar(select(Conversation).where(Conversation.claim_id == claim.id))
        if conversation is None:
            conversation = Conversation(
                claim_id=claim.id, item_id=item.id, claimant_id=claim.claimant_id,
                finder_id=current_user.id, status="open",
            )
            db.add(conversation)
            db.flush()
        conversation_id = conversation.id

    create_notification(
        db=db,
        user_id=claim.claimant_id,
        kind=f"claim_{payload.decision}",
        title="Your ownership claim was " + payload.decision,
        body=(
            "The finder approved your claim. You can now message them to arrange a safe handover."
            if payload.decision == "approved"
            else "The finder did not approve this claim. Review the public listing and any available support guidance."
        ),
        item_id=item.id,
        conversation_id=conversation_id,
    )
    db.commit()
    db.refresh(claim)
    return claim
