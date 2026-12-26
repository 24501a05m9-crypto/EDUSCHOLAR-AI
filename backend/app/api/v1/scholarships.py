from datetime import date, datetime, time, timezone
from math import ceil
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status

from app.core.dependencies import require_admin
from app.repositories.audit_repository import create_audit_log
from app.services.notification_service import notify_students_for_published_scholarship
from app.services.rag_sync_service import (
    deactivate_scholarship_knowledge,
    sync_scholarship_to_rag,
)

from app.schemas.scholarship import (
    ScholarshipCreate,
    ScholarshipUpdate,
    ScholarshipResponse,
    PaginatedScholarshipResponse,
)

from app.repositories.scholarship_repository import (
    create_scholarship,
    get_all_scholarships,
    get_scholarship_by_id,
    update_scholarship,
    delete_scholarship,
    search_scholarships,
    serialize_scholarship,
)

router = APIRouter()


# CREATE SCHOLARSHIP - ADMIN ONLY
@router.post(
    "/",
    response_model=ScholarshipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a scholarship (Admin)",
    description="Create a new scholarship record with optional structured eligibility_criteria.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def add_scholarship(
    scholarship_data: ScholarshipCreate,
    background_tasks: BackgroundTasks,
    admin: dict = Depends(require_admin),
):
    scholarship = create_scholarship(
        scholarship_data.model_dump()
    )
    create_audit_log(
        actor_id=str(admin["_id"]),
        action="SCHOLARSHIP_CREATED",
        entity_type="SCHOLARSHIP",
        entity_id=str(scholarship["_id"]),
        metadata={
            "title": scholarship["title"],
            "is_published": scholarship.get("is_published", False),
        },
    )
    if scholarship.get("is_published") and not scholarship.get("is_archived"):
        background_tasks.add_task(notify_students_for_published_scholarship, scholarship)
        background_tasks.add_task(
            sync_scholarship_to_rag,
            str(scholarship["_id"]),
            actor_id=str(admin["_id"]),
        )
    return serialize_scholarship(scholarship)


# LIST SCHOLARSHIPS - AUTHENTICATED USERS
@router.get(
    "/",
    response_model=list[ScholarshipResponse],
    summary="List published scholarships",
    description="Publicly return all published, non-archived scholarships.",
)
def list_scholarships():
    scholarships = get_all_scholarships()
    return [
        serialize_scholarship(item)
        for item in scholarships
        if item.get("is_published") and not item.get("is_archived")
    ]


# SEARCH & FILTER SCHOLARSHIPS - PUBLIC (PUBLISHED ONLY)
@router.get(
    "/search",
    response_model=PaginatedScholarshipResponse,
    summary="Search and filter scholarships",
    description="Publicly search published, non-archived scholarships by title/provider with filters, sorting, and pagination. Inputs are regex-escaped safely.",
    responses={
        400: {"description": "min_amount cannot be greater than max_amount"},
    },
)
def search_and_filter_scholarships(
    q: Optional[str] = Query(default=None, min_length=1, max_length=200, description="Search title or provider"),
    provider: Optional[str] = Query(default=None, min_length=1, max_length=200),
    category: Optional[str] = Query(default=None),
    education_level: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    source_url: Optional[str] = Query(
        default=None,
        min_length=1,
        max_length=300,
        description="Filter by official information or application portal URL",
    ),
    min_amount: Optional[float] = Query(default=None, ge=0),
    max_amount: Optional[float] = Query(default=None, ge=0),
    deadline_before: Optional[date] = Query(default=None),
    open_only: bool = Query(default=False, description="Only scholarships currently accepting applications"),
    sort_by: Literal["amount", "deadline", "created_at", "title"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    if min_amount is not None and max_amount is not None and min_amount > max_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="min_amount cannot be greater than max_amount",
        )

    deadline_dt = (
        datetime.combine(deadline_before, time.max, tzinfo=timezone.utc)
        if deadline_before is not None
        else None
    )

    items, total = search_scholarships(
        q=q,
        provider=provider,
        category=category,
        education_level=education_level,
        state=state,
        source_url=source_url,
        min_amount=min_amount,
        max_amount=max_amount,
        deadline_before=deadline_dt,
        open_only=open_only,
        include_unpublished=False,
        include_archived=False,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return {
        "items": [serialize_scholarship(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


# ADMIN LIST ALL SCHOLARSHIPS (INCLUDING UNPUBLISHED / ARCHIVED)
@router.get(
    "/admin/all",
    response_model=PaginatedScholarshipResponse,
    summary="List all scholarships (Admin)",
    description="List scholarships with pagination, search, status, provider, state, and category filters.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def admin_list_all_scholarships(
    q: Optional[str] = Query(default=None, min_length=1, max_length=200),
    provider: Optional[str] = Query(default=None, min_length=1, max_length=200),
    category: Optional[str] = Query(default=None),
    education_level: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    source_url: Optional[str] = Query(
        default=None,
        min_length=1,
        max_length=300,
        description="Filter by official information or application portal URL",
    ),
    status_filter: Optional[Literal["published", "unpublished", "archived"]] = Query(
        default=None,
        alias="status",
        description="Filter by publication/archive status",
    ),
    include_unpublished: bool = Query(default=True),
    include_archived: bool = Query(default=True),
    sort_by: Literal["amount", "deadline", "created_at", "title"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    is_published = None
    is_archived = None
    if status_filter == "published":
        is_published = True
        is_archived = False
    elif status_filter == "unpublished":
        is_published = False
        is_archived = False
    elif status_filter == "archived":
        is_archived = True

    items, total = search_scholarships(
        q=q,
        provider=provider,
        category=category,
        education_level=education_level,
        state=state,
        source_url=source_url,
        include_unpublished=include_unpublished,
        include_archived=include_archived,
        is_published=is_published,
        is_archived=is_archived,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return {
        "items": [serialize_scholarship(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


# GET SCHOLARSHIP BY ID - PUBLIC (PUBLISHED ONLY)
@router.get(
    "/{scholarship_id}",
    response_model=ScholarshipResponse,
    summary="Get scholarship by ID",
    description="Publicly retrieve a published, non-archived scholarship by MongoDB ObjectId.",
    responses={
        404: {"description": "Scholarship not found"},
    },
)
def get_scholarship(scholarship_id: str):
    scholarship = get_scholarship_by_id(scholarship_id)

    if (
        scholarship is None
        or not scholarship.get("is_published")
        or scholarship.get("is_archived")
    ):
        raise HTTPException(
            status_code=404,
            detail="Scholarship not found",
        )

    return serialize_scholarship(scholarship)


# UPDATE SCHOLARSHIP - ADMIN ONLY
@router.put(
    "/{scholarship_id}",
    response_model=ScholarshipResponse,
    summary="Update a scholarship (Admin)",
    description="Partially update a scholarship record, including eligibility_criteria, publication, and archive status.",
    responses={
        400: {"description": "No fields provided for update"},
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Scholarship not found"},
    },
)
def edit_scholarship(
    scholarship_id: str,
    scholarship_data: ScholarshipUpdate,
    background_tasks: BackgroundTasks,
    admin: dict = Depends(require_admin),
):
    update_data = scholarship_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No fields provided for update",
        )

    existing = get_scholarship_by_id(scholarship_id)
    was_visible = bool(
        existing and existing.get("is_published") and not existing.get("is_archived")
    )

    if (
        update_data.get("verification_status") == "VERIFIED"
        and "last_verified_at" not in update_data
    ):
        update_data["last_verified_at"] = datetime.now(timezone.utc)

    scholarship = update_scholarship(
        scholarship_id,
        update_data,
    )

    if scholarship is None:
        raise HTTPException(
            status_code=404,
            detail="Scholarship not found",
        )

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="SCHOLARSHIP_UPDATED",
        entity_type="SCHOLARSHIP",
        entity_id=scholarship_id,
        metadata={"updated_fields": sorted(update_data.keys())},
    )

    now_visible = bool(
        scholarship.get("is_published") and not scholarship.get("is_archived")
    )
    if now_visible and not was_visible:
        background_tasks.add_task(notify_students_for_published_scholarship, scholarship)

    background_tasks.add_task(
        sync_scholarship_to_rag,
        scholarship_id,
        actor_id=str(admin["_id"]),
    )

    return serialize_scholarship(scholarship)


# DELETE SCHOLARSHIP - ADMIN ONLY
@router.delete(
    "/{scholarship_id}",
    summary="Delete a scholarship (Admin)",
    description="Delete a scholarship record by MongoDB ObjectId and record an audit log entry.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Scholarship not found"},
    },
)
def remove_scholarship(
    scholarship_id: str,
    admin: dict = Depends(require_admin),
):
    deleted = delete_scholarship(scholarship_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Scholarship not found",
        )

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="SCHOLARSHIP_DELETED",
        entity_type="SCHOLARSHIP",
        entity_id=scholarship_id,
    )
    deactivate_scholarship_knowledge(scholarship_id)

    return {"message": "Scholarship deleted successfully"}