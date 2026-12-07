from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.item import Item
from app.models.media import ItemMedia
from app.storage import local_file_path, read_file

router = APIRouter(tags=["Public media compatibility"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/uploads/{storage_name}")
def legacy_public_media(storage_name: str, db: Session = Depends(get_db)):
    """Keep previously issued /uploads URLs working after moving to object storage."""
    record = db.query(ItemMedia).filter(ItemMedia.storage_name == storage_name).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Public listing media not found.")
    item = db.get(Item, record.item_id)
    if item is None or item.status != "active" or item.is_hidden:
        raise HTTPException(status_code=404, detail="Public listing media not found.")
    path = local_file_path(record.storage_name, private=False)
    headers = {"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"}
    if path is not None:
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Media file not found.")
        return FileResponse(path, media_type=record.content_type, headers=headers)
    return Response(content=read_file(record.storage_name, private=False), media_type=record.content_type, headers=headers)
