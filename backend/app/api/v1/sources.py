from math import ceil
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.dependencies import require_admin
from app.db.mongodb import database
from app.repositories.audit_repository import create_audit_log
from app.services.rag_sync_service import deactivate_source_knowledge
from app.repositories.source_repository import (
    create_source,
    delete_source,
    get_source_by_id,
    list_sources,
    serialize_source,
    update_source,
)
from app.schemas.source import (
    CollectionMethod,
    PaginatedSourceResponse,
    SourceCategory,
    SourceCreate,
    SourceResponse,
    SourceStatus,
    SourceStatusUpdate,
    SourceUpdate,
    SourceVerificationStatus,
)

router = APIRouter()
scholarships_collection = database["scholarships"]


def _raise_duplicate(reason: str):
    if reason == "DUPLICATE_URL":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A scholarship source with this official URL already exists",
        )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="A scholarship source with this name already exists",
    )


@router.post(
    "/",
    response_model=SourceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a scholarship source (Admin)",
    description="Register a new official scholarship source. Secrets and URL credentials are disallowed.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        409: {"description": "Duplicate source name or URL"},
    },
)
def add_source(
    payload: SourceCreate,
    admin: dict = Depends(require_admin),
):
    data = payload.model_dump(mode="json")
    result = create_source(data)
    if isinstance(result, str):
        _raise_duplicate(result)

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="SOURCE_CREATED",
        entity_type="SCHOLARSHIP_SOURCE",
        entity_id=str(result["_id"]),
        metadata={
            "name": result["name"],
            "category": result["category"],
            "verification_status": result["verification_status"],
        },
    )
    return serialize_source(result)


@router.get(
    "/",
    response_model=PaginatedSourceResponse,
    summary="List scholarship sources (Admin)",
    description="List registered scholarship sources with search, category, state, status, verification status, and collection method filters.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def list_all_sources(
    q: Optional[str] = Query(default=None, min_length=1, max_length=200),
    source_url: Optional[str] = Query(default=None, min_length=1, max_length=300),
    category: Optional[SourceCategory] = Query(default=None),
    state: Optional[str] = Query(default=None, max_length=100),
    status_filter: Optional[SourceStatus] = Query(default=None, alias="status"),
    verification_status: Optional[SourceVerificationStatus] = Query(default=None),
    collection_method: Optional[CollectionMethod] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    items, total = list_sources(
        q=q,
        source_url=source_url,
        category=category.value if category else None,
        state=state,
        status=status_filter.value if status_filter else None,
        verification_status=verification_status.value if verification_status else None,
        collection_method=collection_method.value if collection_method else None,
        page=page,
        page_size=page_size,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return {
        "items": [serialize_source(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get(
    "/{source_id}",
    response_model=SourceResponse,
    summary="Get scholarship source details (Admin)",
    description="Retrieve a single scholarship source by MongoDB ObjectId.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Source not found"},
    },
)
def get_source(
    source_id: str,
    admin: dict = Depends(require_admin),
):
    source = get_source_by_id(source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scholarship source not found",
        )
    return serialize_source(source)


@router.put(
    "/{source_id}",
    response_model=SourceResponse,
    summary="Update a scholarship source (Admin)",
    description="Partially update a registered scholarship source.",
    responses={
        400: {"description": "No fields provided for update"},
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Source not found"},
        409: {"description": "Duplicate source name or URL"},
    },
)
def edit_source(
    source_id: str,
    payload: SourceUpdate,
    admin: dict = Depends(require_admin),
):
    update_data = payload.model_dump(exclude_unset=True, mode="json")
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    result = update_source(source_id, update_data)
    if isinstance(result, str):
        _raise_duplicate(result)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scholarship source not found",
        )

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="SOURCE_UPDATED",
        entity_type="SCHOLARSHIP_SOURCE",
        entity_id=source_id,
        metadata={"updated_fields": sorted(update_data.keys())},
    )
    if update_data.get("verification_status") in ("UNVERIFIED", "UNDER_REVIEW"):
        deactivate_source_knowledge(source_id)
    return serialize_source(result)


@router.put(
    "/{source_id}/status",
    response_model=SourceResponse,
    summary="Update scholarship source status (Admin)",
    description="Activate, deactivate, or disable a registered scholarship source.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Source not found"},
    },
)
def change_source_status(
    source_id: str,
    payload: SourceStatusUpdate,
    admin: dict = Depends(require_admin),
):
    result = update_source(source_id, {"status": payload.status.value})
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scholarship source not found",
        )

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="SOURCE_STATUS_UPDATED",
        entity_type="SCHOLARSHIP_SOURCE",
        entity_id=source_id,
        metadata={"status": payload.status.value},
    )
    return serialize_source(result)


@router.delete(
    "/{source_id}",
    summary="Delete a scholarship source (Admin)",
    description="Delete a scholarship source only if no scholarships reference it.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Source not found"},
        409: {"description": "Cannot delete source referenced by scholarships"},
    },
)
def remove_source(
    source_id: str,
    admin: dict = Depends(require_admin),
):
    source = get_source_by_id(source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scholarship source not found",
        )

    if scholarships_collection.find_one({"source_id": source_id}):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete source referenced by existing scholarships. Disable it instead.",
        )

    delete_source(source_id)

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="SOURCE_DELETED",
        entity_type="SCHOLARSHIP_SOURCE",
        entity_id=source_id,
        metadata={"name": source.get("name")},
    )
    return {"message": "Scholarship source deleted successfully"}
