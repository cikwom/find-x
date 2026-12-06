from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.models.reunion import Reunion
from app.models.user import User
from app.schemas import ReunionRead

router = APIRouter(prefix="/reunions", tags=["Successful reunions"])


@router.get("/me", response_model=list[ReunionRead])
def my_reunions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list(db.scalars(
        select(Reunion)
        .where(or_(
            Reunion.finder_id == current_user.id,
            Reunion.claimant_id == current_user.id,
        ))
        .order_by(Reunion.completed_at.desc(), Reunion.id.desc())
    ))
