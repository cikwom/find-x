from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_admin_user, get_db
from app.models.abuse_report import AbuseReport
from app.models.audit_log import AuditLog
from app.models.claim import Claim
from app.models.conversation import Conversation
from app.models.item import Item
from app.models.user import User
from app.notifications import create_notification
from app.schemas import (
    AdminOverview, AdminUserRead, AbuseReportRead, AuditLogRead, ClaimDecision,
    ClaimRead, ItemVisibilityUpdate, ReportDecision, UserStatusUpdate,
)

router = APIRouter(prefix="/admin", tags=["Administration and moderation"])


def record_audit(db: Session, actor_id: int, action: str, entity_type: str, entity_id: int, details: str = ""):
    db.add(AuditLog(
        actor_id=actor_id, action=action, entity_type=entity_type,
        entity_id=entity_id, details=details,
    ))


@router.get("/overview", response_model=AdminOverview)
def overview(
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    count = lambda statement: db.scalar(statement) or 0
    return AdminOverview(
        active_items=count(select(func.count()).select_from(Item).where(
            Item.status == "active", Item.is_hidden.is_(False)
        )),
        hidden_items=count(select(func.count()).select_from(Item).where(Item.is_hidden.is_(True))),
        resolved_items=count(select(func.count()).select_from(Item).where(Item.status == "resolved")),
        pending_claims=count(select(func.count()).select_from(Claim).where(Claim.status == "pending")),
        pending_reports=count(select(func.count()).select_from(AbuseReport).where(AbuseReport.status == "pending")),
        active_users=count(select(func.count()).select_from(User).where(User.is_active.is_(True))),
        suspended_users=count(select(func.count()).select_from(User).where(User.is_active.is_(False))),
    )


@router.get("/users", response_model=list[AdminUserRead])
def list_users(
    q: str | None = Query(default=None, min_length=2, max_length=100),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    statement = select(User)
    if q:
        term = f"%{q.strip()}%"
        statement = statement.where(User.email.ilike(term) | User.display_name.ilike(term))
    return list(db.scalars(
        statement.order_by(User.created_at.desc(), User.id.desc()).limit(limit).offset(offset)
    ))


@router.patch("/users/{user_id}/status", response_model=AdminUserRead)
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if target.id == admin_user.id and not payload.is_active:
        raise HTTPException(status_code=409, detail="You cannot suspend your own administrator account.")
    target.is_active = payload.is_active
    record_audit(
        db, admin_user.id, "user_status_changed", "user", target.id,
        "Activated account" if payload.is_active else "Suspended account",
    )
    db.commit()
    db.refresh(target)
    return target


@router.get("/claims/pending", response_model=list[ClaimRead])
def pending_claims(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    return list(db.scalars(
        select(Claim).where(Claim.status == "pending")
        .order_by(Claim.created_at.asc(), Claim.id.asc()).limit(limit).offset(offset)
    ))


@router.post("/claims/{claim_id}/decision", response_model=ClaimRead)
def admin_decide_claim(
    claim_id: int,
    payload: ClaimDecision,
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    if claim.status != "pending":
        raise HTTPException(status_code=409, detail="This claim has already been reviewed.")

    item = db.get(Item, claim.item_id)
    if item is None or item.is_hidden or item.status != "active":
        raise HTTPException(status_code=409, detail="The listing is not available for claim review.")
    if item.owner_id is None:
        raise HTTPException(status_code=409, detail="This listing has no associated finder account.")

    claim.status = payload.decision
    conversation_id = None
    if payload.decision == "approved":
        conversation = db.scalar(select(Conversation).where(Conversation.claim_id == claim.id))
        if conversation is None:
            conversation = Conversation(
                claim_id=claim.id, item_id=item.id, claimant_id=claim.claimant_id,
                finder_id=item.owner_id, status="open",
            )
            db.add(conversation)
            db.flush()
        conversation_id = conversation.id

    create_notification(
        db, claim.claimant_id, f"claim_{payload.decision}",
        "Your ownership claim was " + payload.decision,
        "An administrator reviewed your ownership claim.",
        item.id, conversation_id,
    )
    record_audit(db, admin_user.id, f"claim_{payload.decision}", "claim", claim.id)
    db.commit()
    db.refresh(claim)
    return claim


@router.get("/reports", response_model=list[AbuseReportRead])
def list_reports(
    report_status: str = Query(default="pending", pattern="^(pending|dismissed|actioned)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    return list(db.scalars(
        select(AbuseReport).where(AbuseReport.status == report_status)
        .order_by(AbuseReport.created_at.asc(), AbuseReport.id.asc()).limit(limit).offset(offset)
    ))


@router.post("/reports/{report_id}/decision", response_model=AbuseReportRead)
def decide_report(
    report_id: int,
    payload: ReportDecision,
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    report = db.get(AbuseReport, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    if report.status != "pending":
        raise HTTPException(status_code=409, detail="This report has already been reviewed.")

    if payload.action == "hide_item":
        item = db.get(Item, report.item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Reported listing not found.")
        item.is_hidden = True
        report.status = "actioned"
        action = "item_hidden_after_report"
    else:
        report.status = "dismissed"
        action = "report_dismissed"

    report.resolution_note = payload.resolution_note
    report.reviewed_by = admin_user.id
    report.reviewed_at = datetime.now(timezone.utc)
    record_audit(db, admin_user.id, action, "abuse_report", report.id, payload.resolution_note or "")
    db.commit()
    db.refresh(report)
    return report


@router.patch("/items/{item_id}/visibility", response_model=dict)
def set_item_visibility(
    item_id: int,
    payload: ItemVisibilityUpdate,
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found.")
    item.is_hidden = payload.hidden
    record_audit(
        db, admin_user.id, "item_hidden" if payload.hidden else "item_restored",
        "item", item.id,
    )
    db.commit()
    return {"item_id": item.id, "hidden": item.is_hidden}


@router.get("/audit-logs", response_model=list[AuditLogRead])
def audit_logs(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
):
    return list(db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit).offset(offset)
    ))
