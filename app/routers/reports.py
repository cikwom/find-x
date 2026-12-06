from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.models.abuse_report import AbuseReport
from app.models.item import Item
from app.models.user import User
from app.schemas import AbuseReportCreate, AbuseReportRead

router = APIRouter(prefix="/reports", tags=["Community reports"])


@router.post("", response_model=AbuseReportRead, status_code=status.HTTP_201_CREATED)
def report_item(
    payload: AbuseReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.get(Item, payload.item_id)
    if item is None or item.status != "active" or item.is_hidden:
        raise HTTPException(status_code=404, detail="Active item listing not found.")
    if item.owner_id == current_user.id:
        raise HTTPException(status_code=403, detail="You cannot report your own listing.")

    existing = db.scalar(select(AbuseReport).where(
        AbuseReport.item_id == item.id,
        AbuseReport.reporter_id == current_user.id,
    ))
    if existing:
        raise HTTPException(status_code=409, detail="You have already reported this listing.")

    report = AbuseReport(
        item_id=item.id,
        reporter_id=current_user.id,
        reason=payload.reason,
        details=payload.details,
        status="pending",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@router.get("/me", response_model=list[AbuseReportRead])
def my_reports(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list(db.scalars(
        select(AbuseReport).where(AbuseReport.reporter_id == current_user.id)
        .order_by(AbuseReport.created_at.desc(), AbuseReport.id.desc())
    ))
