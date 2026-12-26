
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InstitutionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    state: str = Field(min_length=2, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    institution_type: Optional[str] = Field(default=None, max_length=100)
    website: Optional[str] = Field(default=None, max_length=500)

    @field_validator("name", "state")
    @classmethod
    def clean_required_fields(cls, value):
        return value.strip()

    @field_validator("district", "institution_type", "website")
    @classmethod
    def clean_optional_fields(cls, value):
        return value.strip() if value else value


class InstitutionUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    state: Optional[str] = Field(default=None, min_length=2, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    institution_type: Optional[str] = Field(default=None, max_length=100)
    website: Optional[str] = Field(default=None, max_length=500)


class InstitutionResponse(BaseModel):
    id: str
    name: str
    state: str
    district: Optional[str] = None
    institution_type: Optional[str] = None
    website: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
