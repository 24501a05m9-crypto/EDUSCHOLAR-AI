
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import require_admin
from app.db.mongodb import database
from app.repositories.audit_repository import create_audit_log
from app.schemas.institution import (
    InstitutionCreate,
    InstitutionUpdate,
    InstitutionResponse,
)
from app.repositories.institution_repository import (
    create_institution,
    get_all_institutions,
    get_institution_by_id,
    update_institution,
    delete_institution,
    serialize_institution,
)

router = APIRouter()


@router.post(
    "/",
    response_model=InstitutionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an institution (Admin)",
    description="Create a new institution record. Institution names are unique (case-insensitive).",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        409: {"description": "Institution with this name already exists"},
    },
)
def add_institution(
    institution_data: InstitutionCreate,
    admin: dict = Depends(require_admin),
):
    institution = create_institution(
        institution_data.model_dump()
    )

    if institution is None:
        raise HTTPException(
            status_code=409,
            detail="Institution with this name already exists",
        )

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="INSTITUTION_CREATED",
        entity_type="INSTITUTION",
        entity_id=str(institution["_id"]),
        metadata={"name": institution["name"]},
    )

    return serialize_institution(institution)


@router.get(
    "/",
    response_model=list[InstitutionResponse],
    summary="List institutions",
    description="Publicly list all registered institutions sorted by name.",
)
def list_institutions():
    institutions = get_all_institutions()
    return [serialize_institution(item) for item in institutions]


@router.get(
    "/{institution_id}",
    response_model=InstitutionResponse,
    summary="Get institution by ID",
    description="Publicly retrieve a single institution by its MongoDB ObjectId.",
    responses={404: {"description": "Institution not found"}},
)
def get_institution(institution_id: str):
    institution = get_institution_by_id(institution_id)

    if institution is None:
        raise HTTPException(
            status_code=404,
            detail="Institution not found",
        )

    return serialize_institution(institution)


@router.put(
    "/{institution_id}",
    response_model=InstitutionResponse,
    summary="Update an institution (Admin)",
    description="Partially update institution details. Enforces unique institution names.",
    responses={
        400: {"description": "No fields provided for update"},
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Institution not found"},
        409: {"description": "Institution with this name already exists"},
    },
)
def edit_institution(
    institution_id: str,
    institution_data: InstitutionUpdate,
    admin: dict = Depends(require_admin),
):
    update_data = institution_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No fields provided for update",
        )

    institution = update_institution(institution_id, update_data)

    if institution == "DUPLICATE":
        raise HTTPException(
            status_code=409,
            detail="Institution with this name already exists",
        )

    if institution is None:
        raise HTTPException(
            status_code=404,
            detail="Institution not found",
        )

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="INSTITUTION_UPDATED",
        entity_type="INSTITUTION",
        entity_id=institution_id,
        metadata={"updated_fields": sorted(update_data.keys())},
    )

    return serialize_institution(institution)


@router.delete(
    "/{institution_id}",
    summary="Delete an institution (Admin)",
    description="Delete an institution if no student profile references it.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Institution not found"},
        409: {"description": "Cannot delete institution linked to student profiles"},
    },
)
def remove_institution(
    institution_id: str,
    admin: dict = Depends(require_admin),
):
    institution = get_institution_by_id(institution_id)

    if institution is None:
        raise HTTPException(
            status_code=404,
            detail="Institution not found",
        )

    # Prevent deletion if student profiles reference this institution.
    students_collection = database["students"]
    if students_collection.find_one(
        {"institution_id": institution_id}
    ):
        raise HTTPException(
            status_code=409,
            detail="Cannot delete institution linked to student profiles",
        )

    delete_institution(institution_id)

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="INSTITUTION_DELETED",
        entity_type="INSTITUTION",
        entity_id=institution_id,
        metadata={"name": institution.get("name")},
    )

    return {"message": "Institution deleted successfully"}
