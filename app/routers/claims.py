from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.models.claim import Claim
from app.models.item import Item
from app.models.user import User
from app.schemas import ClaimCreate, ClaimRead

router = APIRouter(prefix="/claims", tags=["Private ownership claims"])


@router.post("", response_model=ClaimRead, status_code=status.HTTP_201_CREATED)
def create_claim(
    payload: ClaimCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.get(Item, payload.item_id)
    if item is None or item.status != "active":
        raise HTTPException(status_code=404, detail="Active item listing not found.")

    existing = db.scalar(
        select(Claim).where(
            Claim.item_id == payload.item_id,
            Claim.claimant_id == current_user.id,
        )
    )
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
    db.commit()
    db.refresh(claim)
    return claim


@router.get("/me", response_model=list[ClaimRead])
def my_claims(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list(
        db.scalars(
            select(Claim)
            .where(Claim.claimant_id == current_user.id)
            .order_by(Claim.created_at.desc(), Claim.id.desc())
        )
    )
