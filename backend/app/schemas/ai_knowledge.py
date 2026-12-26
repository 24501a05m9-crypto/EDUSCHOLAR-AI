from datetime import datetime
from enum import Enum
from typing import Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.source import SourceVerificationStatus


class KnowledgeDocType(str, Enum):
    SCHOLARSHIP = "SCHOLARSHIP"
    GUIDELINE = "GUIDELINE"
    APPLICATION_INSTRUCTION = "APPLICATION_INSTRUCTION"
    REQUIRED_DOCUMENTS = "REQUIRED_DOCUMENTS"
    FAQ = "FAQ"


def _validate_optional_http_url(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("source_url must be a valid http:// or https:// URL")
    if parsed.username or parsed.password:
        raise ValueError("source_url must not contain embedded credentials")
    if "." not in parsed.netloc and parsed.hostname != "localhost":
        raise ValueError("source_url must contain a valid hostname")
    return cleaned


class KnowledgeIngestRequest(BaseModel):
    doc_type: KnowledgeDocType
    title: str = Field(min_length=2, max_length=250)
    content: str = Field(min_length=10, max_length=50000)
    source_id: str = Field(min_length=1, max_length=100)
    scholarship_id: Optional[str] = Field(default=None, max_length=100)
    source_url: Optional[str] = Field(default=None, max_length=500)
    last_verified_at: Optional[datetime] = None
    chunk_size: int = Field(default=800, ge=200, le=4000)
    chunk_overlap: int = Field(default=120, ge=0, le=1000)

    @field_validator("title", "content", "source_id")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank")
        return cleaned

    @field_validator("scholarship_id")
    @classmethod
    def strip_optional_id(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("source_url")
    @classmethod
    def validate_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_http_url(value)

    @model_validator(mode="after")
    def validate_chunk_settings(self) -> "KnowledgeIngestRequest":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


class KnowledgeDocumentResponse(BaseModel):
    id: str
    doc_type: KnowledgeDocType
    title: str
    content: str
    chunk_index: int
    total_chunks: int
    scholarship_id: Optional[str] = None
    source_id: str
    source_name: str
    source_url: str
    verification_status: SourceVerificationStatus
    last_verified_at: Optional[datetime] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KnowledgeIngestResponse(BaseModel):
    status: str
    document_key: str
    chunks_created: int
    chunks_deactivated: int
    total_chunks: int
    source_id: str
    source_name: str
    verification_status: SourceVerificationStatus
    last_verified_at: Optional[datetime] = None


class PaginatedKnowledgeResponse(BaseModel):
    items: list[KnowledgeDocumentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class RetrievalResult(BaseModel):
    document_id: str
    doc_type: KnowledgeDocType
    title: str
    source_id: str
    source_name: str
    source_url: str
    supporting_excerpt: str
    last_verified_at: Optional[datetime] = None
    scholarship_id: Optional[str] = None
    score: float
    chunk_index: int
    total_chunks: int
