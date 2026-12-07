import os
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import SessionLocal
from app.models.item import Item
from app.models.media import ItemMedia
from app.models.user import User
from app.scanning import scan_upload
from app.storage import delete_file, local_file_path, read_file, save_file

router = APIRouter(prefix="/items/{item_id}/media", tags=["Item media"])
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_VIDEO_BYTES = 50 * 1024 * 1024
ALLOWED_TYPES = {
    "image/jpeg": (".jpg", MAX_IMAGE_BYTES),
    "image/png": (".png", MAX_IMAGE_BYTES),
    "image/webp": (".webp", MAX_IMAGE_BYTES),
    "video/mp4": (".mp4", MAX_VIDEO_BYTES),
    "video/webm": (".webm", MAX_VIDEO_BYTES),
}


class MediaRead(BaseModel):
    id: int
    item_id: int
    url: str
    original_name: str
    content_type: str
    size_bytes: int


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def valid_signature(content_type: str, data: bytes) -> bool:
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    if content_type == "video/mp4":
        return len(data) >= 12 and data[4:8] == b"ftyp"
    if content_type == "video/webm":
        return data.startswith(b"\x1a\x45\xdf\xa3")
    return False


@router.post("", response_model=MediaRead, status_code=status.HTTP_201_CREATED)
async def upload_item_media(
    item_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.get(Item, item_id)
    if item is None or item.status != "active" or item.is_hidden:
        raise HTTPException(status_code=404, detail="Active item listing not found.")
    if item.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the listing owner can upload its media.")
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, WebP, MP4 and WebM files are allowed.")
    extension, max_bytes = ALLOWED_TYPES[content_type]
    data = await file.read(max_bytes + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail="The uploaded file exceeds the size limit.")
    if not valid_signature(content_type, data):
        raise HTTPException(status_code=415, detail="The file content does not match its declared media type.")
    scan_upload(data)
    storage_name = f"{uuid.uuid4().hex}{extension}"
    save_file(storage_name, data, content_type, private=False)
    record = ItemMedia(
        item_id=item_id, storage_name=storage_name,
        original_name=Path(file.filename or "upload").name[:255],
        content_type=content_type, size_bytes=len(data),
    )
    db.add(record)
    try:
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        delete_file(storage_name, private=False)
        raise
    return MediaRead(
        id=record.id, item_id=record.item_id,
        url=f"/items/{item_id}/media/{record.id}/file",
        original_name=record.original_name, content_type=record.content_type,
        size_bytes=record.size_bytes,
    )


@router.get("/{media_id}/file")
def get_item_media(
    item_id: int,
    media_id: int,
    db: Session = Depends(get_db),
):
    item = db.get(Item, item_id)
    record = db.get(ItemMedia, media_id)
    if item is None or item.status != "active" or item.is_hidden or record is None or record.item_id != item_id:
        raise HTTPException(status_code=404, detail="Public listing media not found.")
    path = local_file_path(record.storage_name, private=False)
    if path is not None:
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Media file not found.")
        return FileResponse(path, media_type=record.content_type, headers={
            "Cache-Control": "public, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        })
    data = read_file(record.storage_name, private=False)
    return Response(content=data, media_type=record.content_type, headers={
        "Cache-Control": "public, max-age=3600",
        "X-Content-Type-Options": "nosniff",
    })
