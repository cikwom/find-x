from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.models.conversation import Conversation
from app.models.item import Item
from app.models.message import ConversationMessage
from app.models.reunion import Reunion
from app.models.user import User
from app.notifications import create_notification
from app.schemas import (
    ConversationRead,
    HandoverConfirmRead,
    HandoverProposal,
    MessageCreate,
    MessageRead,
    OwnerConsent,
)

router = APIRouter(prefix="/conversations", tags=["Secure messaging and handover"])


def get_participant(conversation_id: int, db: Session, user: User) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if user.id not in (conversation.claimant_id, conversation.finder_id):
        raise HTTPException(status_code=403, detail="You are not a participant in this conversation.")
    return conversation


@router.get("", response_model=list[ConversationRead])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list(db.scalars(
        select(Conversation)
        .where(or_(
            Conversation.claimant_id == current_user.id,
            Conversation.finder_id == current_user.id,
        ))
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
    ))


@router.get("/{conversation_id}", response_model=ConversationRead)
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_participant(conversation_id, db, current_user)


@router.get("/{conversation_id}/messages", response_model=list[MessageRead])
def list_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_participant(conversation_id, db, current_user)
    return list(db.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.created_at, ConversationMessage.id)
    ))


@router.post("/{conversation_id}/messages", response_model=MessageRead, status_code=status.HTTP_201_CREATED)
def send_message(
    conversation_id: int,
    payload: MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = get_participant(conversation_id, db, current_user)
    if conversation.status == "completed":
        raise HTTPException(status_code=409, detail="This conversation is closed after handover.")
    message = ConversationMessage(
        conversation_id=conversation.id,
        sender_id=current_user.id,
        body=payload.body,
    )
    recipient_id = (
        conversation.finder_id
        if current_user.id == conversation.claimant_id
        else conversation.claimant_id
    )
    db.add(message)
    create_notification(
        db=db,
        user_id=recipient_id,
        kind="new_message",
        title="You have a new Find-X message",
        body="There is a new private message about an item claim.",
        item_id=conversation.item_id,
        conversation_id=conversation.id,
    )
    db.commit()
    db.refresh(message)
    return message


@router.post("/{conversation_id}/owner-consent", response_model=ConversationRead)
def approve_owner_consent(
    conversation_id: int,
    payload: OwnerConsent,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = get_participant(conversation_id, db, current_user)
    if current_user.id != conversation.claimant_id:
        raise HTTPException(status_code=403, detail="Only the person claiming ownership can give final handover consent.")
    if conversation.status != "open":
        raise HTTPException(status_code=409, detail="Owner consent must be given before a handover is proposed.")
    if not (payload.safety_acknowledged and payload.evidence_reviewed and payload.public_meeting_agreed):
        raise HTTPException(status_code=422, detail="Please confirm all safety checks before approving the handover.")
    conversation.owner_approved = True
    conversation.owner_approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.put("/{conversation_id}/handover", response_model=ConversationRead)
def propose_handover(
    conversation_id: int,
    payload: HandoverProposal,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = get_participant(conversation_id, db, current_user)
    if conversation.status == "completed":
        raise HTTPException(status_code=409, detail="This handover is already completed.")
    if not conversation.owner_approved:
        raise HTTPException(status_code=409, detail="The item owner must review the safety warning and approve the handover first.")
    if payload.handover_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Handover time must be in the future.")

    conversation.handover_location = payload.handover_location
    conversation.handover_at = payload.handover_at
    conversation.status = "handover_proposed"
    conversation.claimant_confirmed = False
    conversation.finder_confirmed = False
    db.commit()
    db.refresh(conversation)
    return conversation


@router.post("/{conversation_id}/handover/confirm", response_model=HandoverConfirmRead)
def confirm_handover(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = get_participant(conversation_id, db, current_user)
    if conversation.status != "handover_proposed":
        raise HTTPException(status_code=409, detail="There is no active handover proposal.")
    if not conversation.owner_approved:
        raise HTTPException(status_code=409, detail="The item owner has not approved this handover.")
    if current_user.id == conversation.claimant_id:
        conversation.claimant_confirmed = True
    else:
        conversation.finder_confirmed = True

    completed = conversation.claimant_confirmed and conversation.finder_confirmed
    if completed:
        conversation.status = "completed"
        item = db.get(Item, conversation.item_id)
        if item is not None:
            item.status = "resolved"
            reunion = db.scalar(select(Reunion).where(Reunion.item_id == item.id))
            if reunion is None:
                db.add(Reunion(
                    item_id=item.id,
                    claim_id=conversation.claim_id,
                    finder_id=conversation.finder_id,
                    claimant_id=conversation.claimant_id,
                    item_name=item.name,
                    handover_location=conversation.handover_location or item.location,
                ))
            for recipient_id in (conversation.claimant_id, conversation.finder_id):
                create_notification(
                    db=db,
                    user_id=recipient_id,
                    kind="reunion_completed",
                    title="A successful Find-X reunion!",
                    body="Both parties confirmed the handover. This item has been marked as returned.",
                    item_id=item.id,
                    conversation_id=conversation.id,
                )

    db.commit()
    db.refresh(conversation)
    return HandoverConfirmRead(
        conversation=conversation,
        completed=completed,
        message=(
            "Both parties confirmed. The item is now marked as returned."
            if completed else "Your confirmation is saved. Waiting for the other party."
        ),
    )
