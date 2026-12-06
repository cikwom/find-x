from datetime import date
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
