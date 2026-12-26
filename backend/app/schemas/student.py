from pydantic import BaseModel, ConfigDict, Field
from typing import Optional


class StudentProfileCreate(BaseModel):
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None

    state: str = Field(max_length=100)
    district: Optional[str] = None

    category: Optional[str] = None
    annual_family_income: Optional[float] = Field(
        default=None, ge=0
    )

    education_level: Optional[str] = None
    course: Optional[str] = None
    institution_id: Optional[str] = None

    academic_percentage: Optional[float] = Field(
        default=None, ge=0, le=100
    )

    current_year: Optional[int] = Field(
        default=None, ge=1, le=10
    )


class StudentProfileUpdate(BaseModel):
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    category: Optional[str] = None
    annual_family_income: Optional[float] = Field(
        default=None, ge=0
    )
    education_level: Optional[str] = None
    course: Optional[str] = None
    institution_id: Optional[str] = None
    academic_percentage: Optional[float] = Field(
        default=None, ge=0, le=100
    )
    current_year: Optional[int] = Field(
        default=None, ge=1, le=10
    )


class StudentProfileResponse(StudentProfileCreate):
    id: str
    user_id: str

    model_config = ConfigDict(from_attributes=True)