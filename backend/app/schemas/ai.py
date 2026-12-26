from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_MESSAGE_LENGTH = 2000
MAX_CONTEXT_MESSAGES = 10


class ChatContextMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)

    @field_validator("content")
    @classmethod
    def strip_and_require_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Context message content must not be empty")
        return cleaned


class AiChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    context: list[ChatContextMessage] = Field(
        default_factory=list,
        max_length=MAX_CONTEXT_MESSAGES,
    )

    @field_validator("message")
    @classmethod
    def strip_and_require_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message must not be empty")
        return cleaned


class AiSourceRef(BaseModel):
    title: str
    url: Optional[str] = None
    last_verified: Optional[datetime] = None


class AiExcerptRef(BaseModel):
    title: str
    excerpt: str
    source_url: Optional[str] = None
    last_verified: Optional[datetime] = None


class AiRelatedScholarship(BaseModel):
    id: Optional[str] = None
    title: str


class AiChatResponse(BaseModel):
    answer: str
    sources: list[AiSourceRef] = Field(default_factory=list)
    supporting_excerpts: list[AiExcerptRef] = Field(default_factory=list)
    related_scholarships: list[AiRelatedScholarship] = Field(default_factory=list)
    last_verified: Optional[datetime] = None
    follow_up_suggestions: list[str] = Field(default_factory=list)


class RecommendationItem(BaseModel):
    scholarship_id: str
    title: str
    provider: str
    amount: Optional[float] = None
    application_deadline: Optional[date] = None
    eligibility_status: Literal["ELIGIBLE", "INCOMPLETE", "UNMATCHED"]
    relevance_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    explanation: str
    official_url: Optional[str] = None
    application_url: Optional[str] = None
    last_verified: Optional[datetime] = None


class RecommendationRefreshRequest(BaseModel):
    """Optional empty body; rejects unexpected fields such as student_id."""

    model_config = ConfigDict(extra="forbid")


class AiRecommendationsResponse(BaseModel):
    generated_at: datetime
    refreshed: bool = False
    disclaimer: str = (
        "These recommendations use rule-based eligibility checks first, followed by "
        "deterministic relevance ranking. Final eligibility and awards are determined "
        "by each scholarship provider."
    )
    items: list[RecommendationItem] = Field(default_factory=list)
