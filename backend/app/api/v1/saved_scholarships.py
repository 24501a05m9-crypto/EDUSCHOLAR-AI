from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.db.mongodb import database
from app.repositories.saved_scholarship_repository import (
    get_saved_scholarships,
    is_scholarship_saved,
    remove_saved_scholarship,
    save_scholarship,
    serialize_saved_scholarship,
)
from app.repositories.scholarship_repository import get_scholarship_by_id

router = APIRouter()
students_collection = database["students"]


def _get_student_id(user_id: str) -> str:
    student = students_collection.find_one({"user_id": user_id})
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found. Please create your profile first.",
        )
    return str(student["_id"])


@router.post(
    "/{scholarship_id}",
    status_code=status.HTTP_201_CREATED,
    summary="Save a scholarship",
    description="Bookmark a published scholarship for the authenticated student.",
)
def bookmark_scholarship(
    scholarship_id: str,
    current_user: dict = Depends(get_current_user),
):
    student_id = _get_student_id(str(current_user["_id"]))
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

    saved = save_scholarship(student_id, scholarship_id)
    if saved is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Scholarship is already saved",
        )

    return serialize_saved_scholarship(saved)


@router.get(
    "/",
    summary="List saved scholarships",
    description="List all scholarships bookmarked by the authenticated student.",
)
def list_saved_scholarships(
    current_user: dict = Depends(get_current_user),
):
    student_id = _get_student_id(str(current_user["_id"]))
    items = get_saved_scholarships(student_id)
    return [serialize_saved_scholarship(item) for item in items]


@router.get(
    "/{scholarship_id}/status",
    summary="Check if scholarship is saved",
    description="Check whether the authenticated student has bookmarked the given scholarship.",
)
def check_saved_status(
    scholarship_id: str,
    current_user: dict = Depends(get_current_user),
):
    student_id = _get_student_id(str(current_user["_id"]))
    return {"scholarship_id": scholarship_id, "is_saved": is_scholarship_saved(student_id, scholarship_id)}


@router.delete(
    "/{scholarship_id}",
    summary="Remove a saved scholarship",
    description="Remove a scholarship bookmark for the authenticated student.",
)
def unbookmark_scholarship(
    scholarship_id: str,
    current_user: dict = Depends(get_current_user),
):
    student_id = _get_student_id(str(current_user["_id"]))
    deleted = remove_saved_scholarship(student_id, scholarship_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved scholarship not found",
        )
    return {"message": "Saved scholarship removed successfully"}
