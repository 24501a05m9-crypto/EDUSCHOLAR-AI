from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ApplicationStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class ApplicationCreate(BaseModel):
    scholarship_id: str
    statement: Optional[str] = Field(default=None, max_length=2000)


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus
    admin_remarks: Optional[str] = Field(default=None, max_length=1000)


class ApplicationResponse(BaseModel):
    id: str
    student_id: str
    scholarship_id: str
    status: ApplicationStatus
    statement: Optional[str] = None
    admin_remarks: Optional[str] = None
    submitted_at: datetime
    updated_at: datetime
    reviewed_at: Optional[datetime] = None
    withdrawn_at: Optional[datetime] = None
