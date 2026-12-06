from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import SessionLocal
from app.models.item import Item
from app.models.user import User
from app.schemas import ItemCreate, ItemFacets, ItemList, ItemRead

router = APIRouter(prefix="/items", tags=["Items"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: ItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = Item(**payload.model_dump(), status="active", owner_id=current_user.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/facets", response_model=ItemFacets)
def discovery_facets(db: Session = Depends(get_db)):
    """Return public filter options and active lost/found counts."""
    active = (Item.status == "active", Item.is_hidden.is_(False))
    total = db.scalar(select(func.count()).select_from(Item).where(*active)) or 0
    lost = db.scalar(
        select(func.count()).select_from(Item).where(*active, Item.item_type == "lost")
    ) or 0
    found = db.scalar(
        select(func.count()).select_from(Item).where(*active, Item.item_type == "found")
    ) or 0
    categories = db.execute(
        select(Item.category, func.count(Item.id))
        .where(*active)
        .group_by(Item.category)
        .order_by(func.lower(Item.category))
    ).all()
    locations = db.execute(
        select(Item.location, func.count(Item.id))
        .where(*active)
        .group_by(Item.location)
        .order_by(func.count(Item.id).desc(), func.lower(Item.location))
        .limit(30)
    ).all()
    return ItemFacets(
        total_active=total,
        lost_count=lost,
        found_count=found,
        categories=[{"value": value, "count": count} for value, count in categories],
        locations=[{"value": value, "count": count} for value, count in locations],
    )


@router.get("", response_model=ItemList)
def list_items(
    item_type: Literal["lost", "found"] | None = Query(default=None),
    category: str | None = Query(default=None, min_length=2, max_length=50),
    location: str | None = Query(default=None, min_length=2, max_length=160),
    q: str | None = Query(default=None, min_length=2, max_length=100),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    sort_by: Literal["date_reported", "name"] = Query(default="date_reported"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    filters = [Item.status == "active", Item.is_hidden.is_(False)]
    if item_type:
        filters.append(Item.item_type == item_type)
    if category:
        filters.append(Item.category.ilike(f"%{category.strip()}%"))
    if location:
        filters.append(Item.location.ilike(f"%{location.strip()}%"))
    if q:
        term = f"%{q.strip()}%"
        filters.append(or_(
            Item.name.ilike(term),
            Item.description.ilike(term),
            Item.category.ilike(term),
            Item.location.ilike(term),
        ))
    if date_from:
        filters.append(Item.date_reported >= date_from)
    if date_to:
        filters.append(Item.date_reported <= date_to)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must be on or before date_to.")

    total = db.scalar(select(func.count()).select_from(Item).where(*filters)) or 0
    sort_column = Item.name if sort_by == "name" else Item.date_reported
    ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
    statement = (
        select(Item).where(*filters).order_by(ordering, Item.id.desc())
        .limit(limit).offset(offset)
    )
    return ItemList(items=list(db.scalars(statement)), total=total, limit=limit, offset=offset)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None or item.status != "active" or item.is_hidden:
        raise HTTPException(status_code=404, detail="Item listing not found.")
    return item
