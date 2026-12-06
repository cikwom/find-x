from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.item import Item
from app.schemas import ItemCreate, ItemList, ItemRead

router = APIRouter(prefix="/items", tags=["Items"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemCreate, db: Session = Depends(get_db)):
    item = Item(**payload.model_dump(), status="active")
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("", response_model=ItemList)
def list_items(
    item_type: Literal["lost", "found"] | None = Query(default=None),
    category: str | None = Query(default=None, min_length=2, max_length=50),
    location: str | None = Query(default=None, min_length=2, max_length=160),
    q: str | None = Query(default=None, min_length=2, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    filters = [Item.status == "active"]
    if item_type:
        filters.append(Item.item_type == item_type)
    if category:
        filters.append(Item.category.ilike(f"%{category.strip()}%"))
    if location:
        filters.append(Item.location.ilike(f"%{location.strip()}%"))
    if q:
        term = f"%{q.strip()}%"
        filters.append(or_(Item.name.ilike(term), Item.description.ilike(term)))

    total = db.scalar(select(func.count()).select_from(Item).where(*filters)) or 0
    statement = (
        select(Item)
        .where(*filters)
        .order_by(Item.date_reported.desc(), Item.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return ItemList(items=list(db.scalars(statement)), total=total, limit=limit, offset=offset)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None or item.status != "active":
        raise HTTPException(status_code=404, detail="Item listing not found.")
    return item
