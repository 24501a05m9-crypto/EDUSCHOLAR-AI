from datetime import date, datetime
from typing import Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.source import SourceVerificationStatus


def _validate_optional_http_url(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must be a valid http:// or https:// URL")
    if parsed.username or parsed.password:
        raise ValueError("URL must not contain embedded credentials")
    if "." not in parsed.netloc and parsed.hostname != "localhost":
        raise ValueError("URL must contain a valid hostname")
    return cleaned


class EligibilityCriteria(BaseModel):
    state: Optional[str] = None
    district: Optional[str] = None
    gender: Optional[str] = None
    category: Optional[str] = None
    education_level: Optional[str] = None
    course: Optional[str] = None
    academic_year: Optional[int] = Field(default=None, ge=1, le=10)
    max_family_income: Optional[float] = Field(default=None, ge=0)
    min_percentage: Optional[float] = Field(default=None, ge=0, le=100)
    institution_type: Optional[str] = None


class ScholarshipCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    provider: str = Field(min_length=2, max_length=200)

    description: str
    amount: float = Field(ge=0)

    category: Optional[str] = None
    education_level: Optional[str] = None

    state: Optional[str] = None
    official_url: Optional[str] = None
    application_url: Optional[str] = None

    application_start_date: Optional[date] = None
    application_deadline: date

    eligibility_criteria: Optional[EligibilityCriteria] = None

    verification_status: Optional[SourceVerificationStatus] = None
    last_verified_at: Optional[datetime] = None
    source_id: Optional[str] = None
    required_documents: Optional[list[str]] = None
    application_instructions: Optional[str] = None

    is_published: bool = False

    @field_validator("official_url", "application_url")
    @classmethod
    def validate_urls(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_http_url(value)


class ScholarshipUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    provider: Optional[str] = None
    description: Optional[str] = None
    amount: Optional[float] = Field(default=None, ge=0)
    category: Optional[str] = None
    education_level: Optional[str] = None
    state: Optional[str] = None
    official_url: Optional[str] = None
    application_url: Optional[str] = None
    application_start_date: Optional[date] = None
    application_deadline: Optional[date] = None
    eligibility_criteria: Optional[EligibilityCriteria] = None
    verification_status: Optional[SourceVerificationStatus] = None
    last_verified_at: Optional[datetime] = None
    source_id: Optional[str] = None
    required_documents: Optional[list[str]] = None
    application_instructions: Optional[str] = None
    is_published: Optional[bool] = None
    is_archived: Optional[bool] = None

    @field_validator("official_url", "application_url")
    @classmethod
    def validate_urls(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_http_url(value)


class ScholarshipResponse(ScholarshipCreate):
    id: str
    verification_status: SourceVerificationStatus = SourceVerificationStatus.UNVERIFIED
    is_archived: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class PaginatedScholarshipResponse(BaseModel):
    items: list[ScholarshipResponse]
    total: int
    page: int
    page_size: int
    total_pages: int