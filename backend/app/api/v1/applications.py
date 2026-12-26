from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from app.core.config import settings

from app.core.dependencies import get_current_user
from app.db.mongodb import database
from app.repositories.application_repository import (
    create_application,
    get_application_by_id,
    get_applications_by_student,
    serialize_application,
    update_application_status,
)
from app.repositories.scholarship_repository import get_scholarship_by_id
from app.schemas.application import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationStatus,
)
from app.schemas.eligibility import EligibilityStatus
from app.services.eligibility_service import evaluate_eligibility
from app.services.notification_service import notify_application_status_change

router = APIRouter()
students_collection = database["students"]


def _get_student_for_user(user_id: str) -> dict:
    student = students_collection.find_one({"user_id": user_id})
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found. Please create your profile first.",
        )
    return student


@router.post(
    "/",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply for a scholarship",
    description="Submit an application for a published scholarship with an open deadline.",
)
def apply_for_scholarship(
    payload: ApplicationCreate,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    student = _get_student_for_user(str(current_user["_id"]))
    scholarship = get_scholarship_by_id(payload.scholarship_id)

    if (
        scholarship is None
        or not scholarship.get("is_published")
        or scholarship.get("is_archived")
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scholarship not found",
        )

    now = datetime.now(timezone.utc)
    tz = ZoneInfo(settings.TIMEZONE)
    start_date = scholarship.get("application_start_date")
    deadline = scholarship.get("application_deadline")

    if isinstance(start_date, datetime):
        start_dt = start_date if start_date.tzinfo else start_date.replace(tzinfo=timezone.utc)
        if now < start_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Scholarship application period has not started yet",
            )
    if isinstance(deadline, datetime):
        # Stored deadlines at midnight UTC represent the entire deadline date in local timezone.
        deadline_date = deadline.date()
        end_of_deadline = datetime.combine(deadline_date, time.max, tzinfo=tz)
        if now.astimezone(tz) > end_of_deadline:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Scholarship application deadline has passed",
            )

    eligibility = evaluate_eligibility(student, scholarship)
    if eligibility["status"] == EligibilityStatus.UNMATCHED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=eligibility["explanation"],
        )

    application = create_application(
        student_id=str(student["_id"]),
        scholarship_id=str(scholarship["_id"]),
        statement=payload.statement,
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already applied for this scholarship",
        )

    background_tasks.add_task(
        notify_application_status_change,
        application=application,
        new_status=ApplicationStatus.SUBMITTED.value,
    )

    return serialize_application(application)


@router.get(
    "/my",
    response_model=list[ApplicationResponse],
    summary="List my applications",
    description="List all scholarship applications submitted by the authenticated student.",
)
def list_my_applications(
    current_user: dict = Depends(get_current_user),
):
    student = _get_student_for_user(str(current_user["_id"]))
    apps = get_applications_by_student(str(student["_id"]))
    return [serialize_application(item) for item in apps]


@router.get(
    "/{application_id}",
    response_model=ApplicationResponse,
    summary="Get application by ID",
    description="Retrieve a specific scholarship application belonging to the authenticated student.",
)
def get_my_application(
    application_id: str,
    current_user: dict = Depends(get_current_user),
):
    student = _get_student_for_user(str(current_user["_id"]))
    application = get_application_by_id(application_id)
    if application is None or application.get("student_id") != str(student["_id"]):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )
    return serialize_application(application)


@router.put(
    "/{application_id}/withdraw",
    response_model=ApplicationResponse,
    summary="Withdraw an application",
    description="Withdraw a submitted or under-review scholarship application.",
)
def withdraw_application(
    application_id: str,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    student = _get_student_for_user(str(current_user["_id"]))
    application = get_application_by_id(application_id)
    if application is None or application.get("student_id") != str(student["_id"]):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    if application.get("status") not in (
        ApplicationStatus.SUBMITTED.value,
        ApplicationStatus.UNDER_REVIEW.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot withdraw application with status '{application.get('status')}'",
        )

    updated = update_application_status(
        application_id,
        ApplicationStatus.WITHDRAWN,
    )
    background_tasks.add_task(
        notify_application_status_change,
        application=updated,
        new_status=ApplicationStatus.WITHDRAWN.value,
    )
    return serialize_application(updated)
