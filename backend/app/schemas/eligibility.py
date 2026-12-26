from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class EligibilityStatus(str, Enum):
    MATCHED = "MATCHED"
    UNMATCHED = "UNMATCHED"
    MISSING = "MISSING"
    INCOMPLETE = "INCOMPLETE"


class EligibilityRequest(BaseModel):
    student_id: str
    scholarship_id: str


class EligibilityRuleResult(BaseModel):
    rule_name: str
    status: EligibilityStatus
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    explanation: str


class EligibilityResponse(BaseModel):
    id: Optional[str] = None
    scholarship_id: str
    student_id: str
    status: EligibilityStatus
    eligible: Optional[bool] = None

    matched_rules: List[str] = Field(default_factory=list)
    failed_rules: List[str] = Field(default_factory=list)
    missing_fields: List[str] = Field(default_factory=list)

    rule_results: List[EligibilityRuleResult] = Field(
        default_factory=list
    )

    explanation: str
    disclaimer: str = (
        "This is an automated preliminary assessment. "
        "Final eligibility is determined by the scholarship provider."
    )
    created_at: Optional[datetime] = None