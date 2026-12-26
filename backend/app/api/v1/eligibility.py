from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.db.mongodb import database
from app.repositories.eligibility_repository import (
    get_eligibility_result_by_id,
    get_eligibility_results_for_student,
    save_eligibility_result,
    serialize_eligibility_result,
)
from app.repositories.scholarship_repository import get_scholarship_by_id
from app.schemas.eligibility import EligibilityResponse
from app.services.eligibility_service import evaluate_eligibility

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
    "/check/{scholarship_id}",
    response_model=EligibilityResponse,
    summary="Check scholarship eligibility",
    description="Evaluate the authenticated student's profile against a published scholarship.",
)
def check_eligibility(
    scholarship_id: str,
    current_user: dict = Depends(get_current_user),
):
    student = _get_student_for_user(str(current_user["_id"]))
    scholarship = get_scholarship_by_id(scholarship_id)

    if (
        scholarship is None
        or not scholarship.get("is_published")
        or scholarship.get("is_archived")
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scholarship not found",
        )

    evaluation = evaluate_eligibility(student, scholarship)
    saved = save_eligibility_result(evaluation)
    return serialize_eligibility_result(saved)


@router.get(
    "/results",
    summary="List eligibility results",
    description="List all saved eligibility assessments for the authenticated student.",
)
def list_my_eligibility_results(
    current_user: dict = Depends(get_current_user),
):
    student = _get_student_for_user(str(current_user["_id"]))
    results = get_eligibility_results_for_student(str(student["_id"]))
    return [serialize_eligibility_result(item) for item in results]


@router.get(
    "/results/{result_id}",
    summary="Get eligibility result by ID",
    description="Retrieve a specific eligibility assessment belonging to the authenticated student.",
)
def get_eligibility_result(
    result_id: str,
    current_user: dict = Depends(get_current_user),
):
    student = _get_student_for_user(str(current_user["_id"]))
    result = get_eligibility_result_by_id(result_id)
    if result is None or result.get("student_id") != str(student["_id"]):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Eligibility result not found",
        )
    return serialize_eligibility_result(result)
