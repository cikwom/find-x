from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ItemCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(min_length=10, max_length=2000)
    category: str = Field(min_length=2, max_length=50)
    location: str = Field(min_length=2, max_length=160)
    date_reported: date
    item_type: Literal["lost", "found"]

    @field_validator("name", "category", "location")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Description must contain at least 10 characters.")
        return value


class ItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    category: str
    location: str
    date_reported: date
    item_type: Literal["lost", "found"]
    status: Literal["active", "resolved"]


class ItemList(BaseModel):
    items: list[ItemRead]
    total: int
    limit: int
    offset: int


class FacetCount(BaseModel):
    value: str
    count: int


class ItemFacets(BaseModel):
    total_active: int
    lost_count: int
    found_count: int
    categories: list[FacetCount]
    locations: list[FacetCount]


class UserCreate(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    display_name: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def normalise_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Display name cannot be blank.")
        return value


class EmailAddressRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)

    @field_validator("email")
    @classmethod
    def normalise_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("Enter a valid email address.")
        return value


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=10, max_length=128)


class UserProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=80)
    in_app_notifications_enabled: bool | None = None

    @field_validator("display_name")
    @classmethod
    def clean_profile_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Display name cannot be blank.")
        return value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    in_app_notifications_enabled: bool
    email_verified: bool
    created_at: datetime


class TokenRead(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class ClaimCreate(BaseModel):
    item_id: int = Field(gt=0)
    evidence_type: Literal[
        "receipt", "serial_number", "distinctive_features", "pre_loss_photo", "other"
    ]
    evidence_details: str = Field(min_length=20, max_length=4000)

    @field_validator("evidence_details")
    @classmethod
    def clean_evidence(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 20:
            raise ValueError("Please provide at least 20 characters of ownership evidence.")
        return value


class ClaimRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    claimant_id: int
    evidence_type: str
    evidence_details: str
    status: Literal["pending", "approved", "rejected", "needs_more_info"]
    created_at: datetime


class ClaimDecision(BaseModel):
    decision: Literal["approved", "rejected"]


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def clean_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be blank.")
        return value


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    sender_id: int
    body: str
    created_at: datetime


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    claim_id: int
    item_id: int
    claimant_id: int
    finder_id: int
    status: Literal["open", "handover_proposed", "completed"]
    handover_location: str | None
    handover_at: datetime | None
    claimant_confirmed: bool
    finder_confirmed: bool
    owner_approved: bool
    owner_approved_at: datetime | None
    created_at: datetime


class OwnerConsent(BaseModel):
    safety_acknowledged: bool
    evidence_reviewed: bool
    public_meeting_agreed: bool


class HandoverProposal(BaseModel):
    handover_location: str = Field(min_length=5, max_length=200)
    handover_at: datetime

    @field_validator("handover_location")
    @classmethod
    def clean_location(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Choose a public handover location.")
        return value

    @field_validator("handover_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Handover time must include a timezone.")
        return value


class HandoverConfirmRead(BaseModel):
    conversation: ConversationRead
    completed: bool
    message: str


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    title: str
    body: str
    related_item_id: int | None
    related_conversation_id: int | None
    is_read: bool
    created_at: datetime
    read_at: datetime | None


class NotificationList(BaseModel):
    items: list[NotificationRead]
    total: int
    unread_count: int
    limit: int
    offset: int


class ReunionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    claim_id: int
    finder_id: int
    claimant_id: int
    item_name: str
    handover_location: str
    completed_at: datetime


class AbuseReportCreate(BaseModel):
    item_id: int = Field(gt=0)
    reason: Literal["spam", "scam", "false_claim", "inappropriate", "unsafe", "other"]
    details: str = Field(min_length=10, max_length=2000)

    @field_validator("details")
    @classmethod
    def clean_report_details(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Please explain the report in at least 10 characters.")
        return value


class AbuseReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    reporter_id: int
    reason: str
    details: str
    status: str
    resolution_note: str | None
    reviewed_by: int | None
    reviewed_at: datetime | None
    created_at: datetime


class ReportDecision(BaseModel):
    action: Literal["dismiss", "hide_item"]
    resolution_note: str | None = Field(default=None, max_length=1000)


class AdminUserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    role: str
    is_active: bool
    created_at: datetime


class UserStatusUpdate(BaseModel):
    is_active: bool


class ItemVisibilityUpdate(BaseModel):
    hidden: bool


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_id: int | None
    action: str
    entity_type: str
    entity_id: int
    details: str
    created_at: datetime


class AdminOverview(BaseModel):
    active_items: int
    hidden_items: int
    resolved_items: int
    pending_claims: int
    pending_reports: int
    active_users: int
    suspended_users: int
