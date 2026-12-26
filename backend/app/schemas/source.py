from datetime import datetime
from enum import Enum
from typing import Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SourceCategory(str, Enum):
    CENTRAL_GOVERNMENT = "CENTRAL_GOVERNMENT"
    STATE_GOVERNMENT = "STATE_GOVERNMENT"
    UNIVERSITY = "UNIVERSITY"
    PRIVATE_FOUNDATION = "PRIVATE_FOUNDATION"
    CORPORATE = "CORPORATE"
    OTHER = "OTHER"


class CollectionMethod(str, Enum):
    OFFICIAL_API = "OFFICIAL_API"
    RSS = "RSS"
    PERMITTED_WEBSITE_MONITORING = "PERMITTED_WEBSITE_MONITORING"
    MANUAL_IMPORT = "MANUAL_IMPORT"


class SourceStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    DISABLED = "DISABLED"


class SourceVerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    UNDER_REVIEW = "UNDER_REVIEW"


def _validate_official_url(value: str) -> str:
    cleaned = value.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("official_url must be a valid http:// or https:// URL")
    if parsed.username or parsed.password:
        raise ValueError("official_url must not contain embedded credentials")
    if "." not in parsed.netloc and parsed.hostname != "localhost":
        raise ValueError("official_url must contain a valid hostname")
    return cleaned


class SourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    official_url: str = Field(min_length=10, max_length=500)
    organization: str = Field(min_length=2, max_length=200)
    category: SourceCategory
    state: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)
    collection_method: CollectionMethod = CollectionMethod.MANUAL_IMPORT
    status: SourceStatus = SourceStatus.ACTIVE
    verification_status: SourceVerificationStatus = SourceVerificationStatus.UNVERIFIED
    auto_collect_enabled: bool = False
    admin_notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("name", "organization")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank")
        return cleaned

    @field_validator("state", "description", "admin_notes")
    @classmethod
    def strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("official_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return _validate_official_url(value)


class SourceUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    official_url: Optional[str] = Field(default=None, min_length=10, max_length=500)
    organization: Optional[str] = Field(default=None, min_length=2, max_length=200)
    category: Optional[SourceCategory] = None
    state: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)
    collection_method: Optional[CollectionMethod] = None
    status: Optional[SourceStatus] = None
    verification_status: Optional[SourceVerificationStatus] = None
    auto_collect_enabled: Optional[bool] = None
    admin_notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("name", "organization")
    @classmethod
    def strip_non_empty(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank")
        return cleaned

    @field_validator("state", "description", "admin_notes")
    @classmethod
    def strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("official_url")
    @classmethod
    def validate_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _validate_official_url(value)


class SourceStatusUpdate(BaseModel):
    status: SourceStatus


class SourceResponse(BaseModel):
    id: str
    name: str
    official_url: str
    organization: str
    category: SourceCategory
    state: Optional[str] = None
    description: Optional[str] = None
    collection_method: CollectionMethod
    status: SourceStatus
    verification_status: SourceVerificationStatus
    last_checked_at: Optional[datetime] = None
    last_successful_collection_at: Optional[datetime] = None
    auto_collect_enabled: bool = False
    consecutive_failures: int = 0
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    admin_notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PaginatedSourceResponse(BaseModel):
    items: list[SourceResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
