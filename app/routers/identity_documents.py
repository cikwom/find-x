import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_admin_user, get_current_user, get_db
from app.models.audit_log import AuditLog
from app.models.conversation import Conversation
from app.models.identity_document import ParticipantIdentityDocument
from app.models.user import User
from app.scanning import scan_upload
from app.storage import delete_file, local_file_path, read_file, save_file

router = APIRouter(tags=["Private participant identity documents"])
MAX_BYTES = 10 * 1024 * 1024
ALLOWED = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
DOCUMENT_TYPES = {"drivers_license", "utility_bill", "other"}


class IdentityDocumentRead(BaseModel):
    id: int
    conversation_id: int
    document_type: str
    status: str
    original_name: str
    size_bytes: int
    uploaded_at: datetime
    reviewed_at: datetime | None
    rejection_reason: str | None


class IdentityDecision(BaseModel):
    decision: str
    rejection_reason: str | None = Field(default=None, max_length=500)


def _signature_ok(content_type: str, data: bytes) -> bool:
    return (
        (content_type == "application/pdf" and data.startswith(b"%PDF-"))
        or (content_type == "image/jpeg" and data.startswith(b"\xff\xd8\xff"))
        or (content_type == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n"))
        or (content_type == "image/webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP")
    )


def _participant_conversation(conversation_id: int, user: User, db: Session) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if user.id not in {conversation.claimant_id, conversation.finder_id}:
        raise HTTPException(status_code=403, detail="You are not a participant in this conversation.")
    return conversation


def _read(row: ParticipantIdentityDocument) -> IdentityDocumentRead:
    return IdentityDocumentRead(
        id=row.id, conversation_id=row.conversation_id, document_type=row.document_type,
        status=row.status, original_name=row.original_name, size_bytes=row.size_bytes,
        uploaded_at=row.uploaded_at, reviewed_at=row.reviewed_at, rejection_reason=row.rejection_reason,
    )


@router.post("/conversations/{conversation_id}/identity-document", response_model=IdentityDocumentRead, status_code=201)
async def upload_identity_document(
    conversation_id: int,
    file: UploadFile = File(...),
    document_type: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = _participant_conversation(conversation_id, user, db)
    if conversation.status != "open":
        raise HTTPException(status_code=409, detail="Identity documents can only be submitted before handover is completed.")
    if document_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=422, detail="Choose a supported identity document type.")
    if db.scalar(select(ParticipantIdentityDocument.id).where(
        ParticipantIdentityDocument.conversation_id == conversation_id,
        ParticipantIdentityDocument.user_id == user.id,
    )):
        raise HTTPException(status_code=409, detail="You have already submitted an identity document for this conversation.")
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED:
        raise HTTPException(status_code=415, detail="Upload a PDF, JPEG, PNG or WebP document.")
    data = await file.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The identity document is empty.")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Identity documents must be 10 MB or smaller.")
    if not _signature_ok(content_type, data):
        raise HTTPException(status_code=415, detail="The file content does not match its declared type.")
    scan_upload(data)
    storage_name = f"{uuid.uuid4().hex}{ALLOWED[content_type]}"
    save_file(storage_name, data, content_type, private=True)
    safe_name = Path((file.filename or "identity-document").replace("\\", "/")).name[:255] or "identity-document"
    row = ParticipantIdentityDocument(
        conversation_id=conversation_id, user_id=user.id, storage_name=storage_name,
        original_name=safe_name, document_type=document_type, content_type=content_type, size_bytes=len(data),
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        delete_file(storage_name, private=True)
        raise
    return _read(row)


@router.get("/conversations/{conversation_id}/identity-document", response_model=IdentityDocumentRead | None)
def own_identity_document(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _participant_conversation(conversation_id, user, db)
    row = db.scalar(select(ParticipantIdentityDocument).where(
        ParticipantIdentityDocument.conversation_id == conversation_id,
        ParticipantIdentityDocument.user_id == user.id,
    ))
    return _read(row) if row else None


@router.get("/admin/identity-documents", response_model=list[IdentityDocumentRead])
def pending_identity_documents(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    rows = db.scalars(select(ParticipantIdentityDocument).where(
        ParticipantIdentityDocument.status == "pending"
    ).order_by(ParticipantIdentityDocument.uploaded_at.asc()).limit(limit).offset(offset))
    return [_read(row) for row in rows]


@router.get("/admin/identity-documents/{document_id}/download")
def download_identity_document(
    document_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    row = db.get(ParticipantIdentityDocument, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Identity document not found.")
    headers = {
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox",
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(row.original_name),
    }
    path = local_file_path(row.storage_name, private=True)
    if path is not None:
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Identity document file is unavailable.")
        from fastapi.responses import FileResponse
        return FileResponse(path, media_type=row.content_type, filename=row.original_name, headers=headers)
    return Response(read_file(row.storage_name, private=True), media_type=row.content_type, headers=headers)


@router.post("/admin/identity-documents/{document_id}/review", response_model=IdentityDocumentRead)
def review_identity_document(
    document_id: int,
    payload: IdentityDecision,
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    if payload.decision not in {"approved", "rejected"}:
        raise HTTPException(status_code=422, detail="Decision must be approved or rejected.")
    reason = (payload.rejection_reason or "").strip() or None
    if payload.decision == "rejected" and not reason:
        raise HTTPException(status_code=422, detail="Provide a reason when rejecting a document.")
    row = db.get(ParticipantIdentityDocument, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Identity document not found.")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="This identity document has already been reviewed.")
    row.status = payload.decision
    row.rejection_reason = reason if payload.decision == "rejected" else None
    row.reviewed_by_id = admin.id
    row.reviewed_at = datetime.now(timezone.utc)
    db.add(AuditLog(
        actor_id=admin.id, action=f"identity_document_{payload.decision}",
        entity_type="identity_document", entity_id=row.id,
        details="Identity document review completed; no document contents recorded.",
    ))
    db.commit()
    db.refresh(row)
    return _read(row)


@router.delete("/admin/identity-documents/expired", response_model=dict)
def delete_expired_identity_documents(
    db: Session = Depends(get_db),
    admin: User = Depends(get_admin_user),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    rows = list(db.scalars(select(ParticipantIdentityDocument).where(
        ParticipantIdentityDocument.reviewed_at.is_not(None),
        ParticipantIdentityDocument.reviewed_at < cutoff,
    )))
    for row in rows:
        delete_file(row.storage_name, private=True)
        db.delete(row)
    if rows:
        db.add(AuditLog(
            actor_id=admin.id, action="identity_documents_retention_cleanup",
            entity_type="identity_document", entity_id=0,
            details=f"Deleted {len(rows)} reviewed identity document record(s) older than 30 days.",
        ))
        db.commit()
    return {"deleted": len(rows), "retention_days_after_review": 30}
