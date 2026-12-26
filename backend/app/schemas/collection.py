from datetime import date, datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.scholarship import EligibilityCriteria, _validate_optional_http_url
from pydantic import field_validator


class CollectionTriggerType(str, Enum):
    MANUAL = "MANUAL"
    SCHEDULED = "SCHEDULED"
    CSV_IMPORT = "CSV_IMPORT"


class CollectionRunStatus(str, Enum):
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class ReviewStatus(str, Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ReviewChangeType(str, Enum):
    NEW = "NEW"
    UPDATE_CONFLICT = "UPDATE_CONFLICT"
    DUPLICATE = "DUPLICATE"


class ExtractedScholarshipData(BaseModel):
    title: str = Field(min_length=2, max_length=250)
    provider: Optional[str] = Field(default=None, max_length=250)
    description: Optional[str] = Field(default=None, max_length=8000)
    amount: Optional[float] = Field(default=None, ge=0)
    category: Optional[str] = Field(default=None, max_length=150)
    education_level: Optional[str] = Field(default=None, max_length=150)
    course: Optional[str] = Field(default=None, max_length=250)
    state: Optional[str] = Field(default=None, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    official_url: Optional[str] = Field(default=None, max_length=500)
    application_url: Optional[str] = Field(default=None, max_length=500)
    faq_url: Optional[str] = Field(default=None, max_length=500)
    application_start_date: Optional[date] = None
    application_deadline: Optional[date] = None
    required_documents: Optional[list[str]] = None
    application_instructions: Optional[str] = Field(default=None, max_length=4000)
    eligibility_criteria: Optional[EligibilityCriteria] = None


class CollectionRunResponse(BaseModel):
    id: str
    source_id: Optional[str] = None
    source_name: Optional[str] = None
    trigger_type: CollectionTriggerType
    actor_id: Optional[str] = None
    status: CollectionRunStatus
    started_at: datetime
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    records_fetched: int = 0
    records_staged: int = 0
    records_updated: int = 0
    records_skipped: int = 0
    records_failed: int = 0
    duplicates_detected: int = 0
    errors: list[str] = Field(default_factory=list)
    notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PaginatedCollectionRunsResponse(BaseModel):
    items: list[CollectionRunResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReviewQueueItemResponse(BaseModel):
    id: str
    source_id: str
    source_name: str
    source_url: str
    external_id: Optional[str] = None
    dedupe_key: str
    collection_run_id: Optional[str] = None
    review_status: ReviewStatus
    change_type: ReviewChangeType
    matched_scholarship_id: Optional[str] = None
    extracted_data: dict[str, Any]
    validation_issues: list[str] = Field(default_factory=list)
    official_evidence_url: Optional[str] = None
    collected_at: datetime
    updated_at: datetime
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    review_notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ReviewQueueDetailResponse(ReviewQueueItemResponse):
    matched_scholarship: Optional[dict[str, Any]] = None


class PaginatedReviewQueueResponse(BaseModel):
    items: list[ReviewQueueItemResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReviewApproveRequest(BaseModel):
    """Optional corrections supplied by admin when approving a staged record."""

    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    provider: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, min_length=1, max_length=8000)
    amount: Optional[float] = Field(default=None, ge=0)
    category: Optional[str] = None
    education_level: Optional[str] = None
    state: Optional[str] = None
    official_url: Optional[str] = Field(default=None, max_length=500)
    application_url: Optional[str] = Field(default=None, max_length=500)
    application_start_date: Optional[date] = None
    application_deadline: Optional[date] = None
    required_documents: Optional[list[str]] = None
    application_instructions: Optional[str] = None
    eligibility_criteria: Optional[EligibilityCriteria] = None
    publish: bool = True
    review_notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("official_url", "application_url")
    @classmethod
    def validate_urls(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_http_url(value)


class ReviewRejectRequest(BaseModel):
    review_notes: str = Field(min_length=2, max_length=2000)

    @field_validator("review_notes")
    @classmethod
    def strip_notes(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("review_notes must not be blank")
        return cleaned


class CollectionStatusResponse(BaseModel):
    scheduler_enabled: bool
    interval_minutes: int
    auto_publish_enabled: bool
    total_sources: int
    active_sources: int
    auto_collect_sources: int
    failed_sources: int
    pending_review_count: int
    last_run: Optional[CollectionRunResponse] = None
