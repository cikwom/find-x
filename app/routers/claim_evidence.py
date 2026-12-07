import os
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.models.claim import Claim
from app.models.claim_evidence import ClaimEvidence
from app.models.item import Item
from app.models.user import User
from app.scanning import scan_upload
from app.storage import delete_file, local_file_path, read_file, save_file

router = APIRouter(prefix="/claims/{claim_id}/evidence", tags=["Private claim evidence"])

MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


class EvidenceRead(BaseModel):
    id: int
    claim_id: int
    original_name: str
    content_type: str
    size_bytes: int
    created_at: datetime
    download_url: str


def valid_signature(content_type: str, data: bytes) -> bool:
    if content_type == "application/pdf":
        return data.startswith(b"%PDF-")
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    return False


def get_claim_or_404(claim_id: int, db: Session) -> Claim:
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return claim


def can_view_evidence(claim: Claim, current_user: User, db: Session) -> bool:
    if current_user.role == "admin" or claim.claimant_id == current_user.id:
        return True
    item = db.get(Item, claim.item_id)
    return item is not None and item.owner_id == current_user.id


def to_read(evidence: ClaimEvidence) -> EvidenceRead:
    return EvidenceRead(
        id=evidence.id,
        claim_id=evidence.claim_id,
        original_name=evidence.original_name,
        content_type=evidence.content_type,
        size_bytes=evidence.size_bytes,
        created_at=evidence.created_at,
        download_url=f"/claims/{evidence.claim_id}/evidence/{evidence.id}/download",
    )


@router.post("", response_model=EvidenceRead, status_code=status.HTTP_201_CREATED)
async def upload_claim_evidence(
    claim_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    claim = get_claim_or_404(claim_id, db)
    if claim.claimant_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the claimant can upload ownership evidence.")
    if claim.status != "pending":
        raise HTTPException(status_code=409, detail="Evidence can only be added while the claim is pending.")

    existing_count = db.scalar(
        select(func.count()).select_from(ClaimEvidence).where(ClaimEvidence.claim_id == claim_id)
    ) or 0
    if existing_count >= 5:
        raise HTTPException(status_code=409, detail="A claim can contain at most five evidence files.")

    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Evidence must be a PDF, JPEG, PNG or WebP file.")

    data = await file.read(MAX_EVIDENCE_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded evidence file is empty.")
    if len(data) > MAX_EVIDENCE_BYTES:
        raise HTTPException(status_code=413, detail="Evidence files must be 10 MB or smaller.")
    if not valid_signature(content_type, data):
        raise HTTPException(status_code=415, detail="The file content does not match its declared type.")
    scan_upload(data)

    storage_name = f"{uuid.uuid4().hex}{ALLOWED_TYPES[content_type]}"
    save_file(storage_name, data, content_type, private=True)

    safe_original_name = Path((file.filename or "evidence").replace("\\", "/")).name[:255]
    evidence = ClaimEvidence(
        claim_id=claim_id,
        uploaded_by_id=current_user.id,
        storage_name=storage_name,
        original_name=safe_original_name or "evidence",
        content_type=content_type,
        size_bytes=len(data),
    )
    db.add(evidence)
    try:
        db.commit()
        db.refresh(evidence)
    except Exception:
        db.rollback()
        delete_file(storage_name, private=True)
        raise
    return to_read(evidence)


@router.get("", response_model=list[EvidenceRead])
def list_claim_evidence(
    claim_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    claim = get_claim_or_404(claim_id, db)
    if not can_view_evidence(claim, current_user, db):
        raise HTTPException(status_code=403, detail="You are not allowed to view this claim's evidence.")
    records = db.scalars(
        select(ClaimEvidence)
        .where(ClaimEvidence.claim_id == claim_id)
        .order_by(ClaimEvidence.created_at.asc(), ClaimEvidence.id.asc())
    )
    return [to_read(record) for record in records]


@router.get("/{evidence_id}/download")
def download_claim_evidence(
    claim_id: int,
    evidence_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    claim = get_claim_or_404(claim_id, db)
    if not can_view_evidence(claim, current_user, db):
        raise HTTPException(status_code=403, detail="You are not allowed to download this claim's evidence.")
    evidence = db.get(ClaimEvidence, evidence_id)
    if evidence is None or evidence.claim_id != claim_id:
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    headers = {
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox",
    }
    path = local_file_path(evidence.storage_name, private=True)
    if path is not None:
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Evidence file is no longer available.")
        return FileResponse(path, media_type=evidence.content_type, filename=evidence.original_name, headers=headers)
    from urllib.parse import quote
    headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(evidence.original_name)
    return Response(
        content=read_file(evidence.storage_name, private=True),
        media_type=evidence.content_type,
        headers=headers,
    )
