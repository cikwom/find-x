from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.user import User


def create_notification(
    db: Session,
    user_id: int,
    kind: str,
    title: str,
    body: str,
    item_id: int | None = None,
    conversation_id: int | None = None,
) -> None:
    recipient = db.get(User, user_id)
    if recipient is None or not recipient.in_app_notifications_enabled:
        return
    db.add(Notification(
        user_id=user_id,
        kind=kind,
        title=title,
        body=body,
        related_item_id=item_id,
        related_conversation_id=conversation_id,
    ))
