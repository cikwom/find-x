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


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str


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
