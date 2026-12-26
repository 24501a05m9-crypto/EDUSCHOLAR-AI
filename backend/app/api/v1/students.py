
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from app.db.mongodb import database
from app.core.dependencies import get_current_user
from app.repositories.institution_repository import get_institution_by_id
from app.schemas.student import (
    StudentProfileCreate,
    StudentProfileUpdate,
    StudentProfileResponse,
)
from app.services.notification_service import notify_account_event

router = APIRouter()

students_collection = database["students"]


def _validate_institution_reference(institution_id: str | None) -> None:
    if institution_id is not None and institution_id.strip() != "":
        if get_institution_by_id(institution_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected institution not found",
            )

# One profile per user
students_collection.create_index(
    "user_id",
    unique=True,
    name="unique_student_user"
)


def serialize_student(student: dict) -> dict:
    return {
        "id": str(student["_id"]),
        "user_id": student["user_id"],
        "date_of_birth": student.get("date_of_birth"),
        "gender": student.get("gender"),
        "state": student["state"],
        "district": student.get("district"),
        "category": student.get("category"),
        "annual_family_income": student.get("annual_family_income"),
        "education_level": student.get("education_level"),
        "course": student.get("course"),
        "institution_id": student.get("institution_id"),
        "academic_percentage": student.get("academic_percentage"),
        "current_year": student.get("current_year"),
    }


@router.post(
    "/profile",
    response_model=StudentProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create student profile",
    description="Create the authenticated student's academic and eligibility profile. One profile per user.",
    responses={
        401: {"description": "Authentication required"},
        409: {"description": "Student profile already exists"},
    },
)
def create_student_profile(
    profile_data: StudentProfileCreate,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    user_id = str(current_user["_id"])

    existing_profile = students_collection.find_one(
        {"user_id": user_id}
    )

    if existing_profile:
        raise HTTPException(
            status_code=409,
            detail="Student profile already exists"
        )

    _validate_institution_reference(profile_data.institution_id)

    now = datetime.now(timezone.utc)

    student_document = profile_data.model_dump()
    student_document.update({
        "user_id": user_id,
        "created_at": now,
        "updated_at": now,
    })

    result = students_collection.insert_one(student_document)

    student = students_collection.find_one(
        {"_id": result.inserted_id}
    )

    background_tasks.add_task(
        notify_account_event,
        user_id=user_id,
        title="Student Profile Created",
        message="Your student profile is saved. You can now check scholarship eligibility and apply.",
        event_key=f"profile_created:{now.isoformat()}",
        link="/student/profile",
    )

    return serialize_student(student)


@router.get(
    "/profile",
    response_model=StudentProfileResponse,
    summary="Get student profile",
    description="Retrieve the authenticated student's profile.",
    responses={
        401: {"description": "Authentication required"},
        404: {"description": "Student profile not found"},
    },
)
def get_student_profile(
    current_user: dict = Depends(get_current_user),
):
    user_id = str(current_user["_id"])

    student = students_collection.find_one(
        {"user_id": user_id}
    )

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student profile not found"
        )

    return serialize_student(student)


@router.put(
    "/profile",
    response_model=StudentProfileResponse,
    summary="Update student profile",
    description="Partially update the authenticated student's profile fields.",
    responses={
        400: {"description": "No fields provided for update"},
        401: {"description": "Authentication required"},
        404: {"description": "Student profile not found"},
    },
)
def update_student_profile(
    profile_data: StudentProfileUpdate,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    user_id = str(current_user["_id"])

    student = students_collection.find_one(
        {"user_id": user_id}
    )

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student profile not found"
        )

    update_data = profile_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No fields provided for update"
        )

    if "institution_id" in update_data:
        _validate_institution_reference(update_data.get("institution_id"))

    now = datetime.now(timezone.utc)
    update_data["updated_at"] = now

    students_collection.update_one(
        {"user_id": user_id},
        {"$set": update_data}
    )

    updated_student = students_collection.find_one(
        {"user_id": user_id}
    )

    background_tasks.add_task(
        notify_account_event,
        user_id=user_id,
        title="Student Profile Updated",
        message="Your student profile details were updated. Consider recalculating scholarship eligibility.",
        event_key=f"profile_updated:{now.isoformat()}",
        link="/student/eligibility",
    )

    return serialize_student(updated_student)
