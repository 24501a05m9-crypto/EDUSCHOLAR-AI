from math import ceil
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.core.config import settings
from app.core.dependencies import require_admin
from app.repositories.collection_repository import (
    count_pending_review_items,
    get_collection_run_by_id,
    get_latest_collection_run,
    get_review_item_by_id,
    list_collection_runs,
    list_review_items,
    serialize_collection_run,
    serialize_review_item,
)
from app.repositories.scholarship_repository import (
    get_scholarship_by_id,
    serialize_scholarship,
)
from app.repositories.source_repository import sources_collection
from app.schemas.collection import (
    CollectionRunResponse,
    CollectionRunStatus,
    CollectionStatusResponse,
    CollectionTriggerType,
    PaginatedCollectionRunsResponse,
    PaginatedReviewQueueResponse,
    ReviewApproveRequest,
    ReviewChangeType,
    ReviewQueueDetailResponse,
    ReviewQueueItemResponse,
    ReviewRejectRequest,
    ReviewStatus,
)
from app.services.collection_service import (
    MAX_CSV_BYTES,
    approve_review_item,
    expire_past_deadline_scholarships,
    import_scholarships_from_csv,
    reject_review_item,
    run_collection_for_all_active_sources,
    run_collection_for_source,
)

router = APIRouter()


@router.get(
    "/status",
    response_model=CollectionStatusResponse,
    summary="Collection scheduler and queue status (Admin)",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def get_collection_status(admin: dict = Depends(require_admin)):
    last_run = get_latest_collection_run()
    return {
        "scheduler_enabled": settings.COLLECTION_SCHEDULER_ENABLED,
        "interval_minutes": settings.COLLECTION_INTERVAL_MINUTES,
        "auto_publish_enabled": settings.COLLECTION_AUTO_PUBLISH_ENABLED,
        "total_sources": sources_collection.count_documents({}),
        "active_sources": sources_collection.count_documents({"status": "ACTIVE"}),
        "auto_collect_sources": sources_collection.count_documents(
            {
                "status": "ACTIVE",
                "auto_collect_enabled": True,
                "collection_method": {"$ne": "MANUAL_IMPORT"},
            }
        ),
        "failed_sources": sources_collection.count_documents(
            {"consecutive_failures": {"$gt": 0}}
        ),
        "pending_review_count": count_pending_review_items(),
        "last_run": serialize_collection_run(last_run) if last_run else None,
    }


@router.post(
    "/sources/{source_id}/run",
    response_model=CollectionRunResponse,
    summary="Run collection for one source (Admin)",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Source not found"},
    },
)
def trigger_source_collection(
    source_id: str,
    admin: dict = Depends(require_admin),
):
    return run_collection_for_source(
        source_id,
        trigger_type="MANUAL",
        actor_id=str(admin["_id"]),
    )


@router.post(
    "/run-all",
    response_model=list[CollectionRunResponse],
    summary="Run collection for all active automated sources (Admin)",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def trigger_all_sources_collection(admin: dict = Depends(require_admin)):
    return run_collection_for_all_active_sources(
        trigger_type="MANUAL",
        actor_id=str(admin["_id"]),
    )


@router.post(
    "/sources/{source_id}/import-csv",
    response_model=CollectionRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Import scholarship CSV into admin review queue (Admin)",
    description=(
        "Upload raw UTF-8 CSV content (`Content-Type: text/csv`) to stage records "
        "for manual admin verification. Maximum 2 MB and 500 rows. Never auto-publishes."
    ),
    responses={
        400: {"description": "Invalid, empty, or oversized CSV"},
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Source not found"},
    },
)
async def import_csv_for_source(
    source_id: str,
    request: Request,
    admin: dict = Depends(require_admin),
):
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV file exceeds maximum allowed size ({MAX_CSV_BYTES // (1024 * 1024)} MB)",
        )
    csv_bytes = await request.body()
    return import_scholarships_from_csv(
        source_id=source_id,
        csv_bytes=csv_bytes,
        actor_id=str(admin["_id"]),
    )


@router.post(
    "/expire",
    summary="Archive past-deadline scholarships and deactivate stale RAG chunks (Admin)",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def trigger_expiry_check(admin: dict = Depends(require_admin)):
    return expire_past_deadline_scholarships(actor_id=str(admin["_id"]))


@router.get(
    "/runs",
    response_model=PaginatedCollectionRunsResponse,
    summary="List collection run history (Admin)",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def list_runs(
    source_id: Optional[str] = Query(default=None),
    status_filter: Optional[CollectionRunStatus] = Query(default=None, alias="status"),
    trigger_type: Optional[CollectionTriggerType] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    items, total = list_collection_runs(
        source_id=source_id,
        status=status_filter.value if status_filter else None,
        trigger_type=trigger_type.value if trigger_type else None,
        page=page,
        page_size=page_size,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return {
        "items": [serialize_collection_run(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get(
    "/runs/{run_id}",
    response_model=CollectionRunResponse,
    summary="Get collection run details (Admin)",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Collection run not found"},
    },
)
def get_run(
    run_id: str,
    admin: dict = Depends(require_admin),
):
    run = get_collection_run_by_id(run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection run not found",
        )
    return serialize_collection_run(run)


@router.get(
    "/review",
    response_model=PaginatedReviewQueueResponse,
    summary="List scholarship review queue (Admin)",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def list_review_queue(
    review_status: Optional[ReviewStatus] = Query(default=None),
    source_id: Optional[str] = Query(default=None),
    change_type: Optional[ReviewChangeType] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    items, total = list_review_items(
        review_status=review_status.value if review_status else None,
        source_id=source_id,
        change_type=change_type.value if change_type else None,
        page=page,
        page_size=page_size,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return {
        "items": [serialize_review_item(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get(
    "/review/{review_id}",
    response_model=ReviewQueueDetailResponse,
    summary="Get scholarship review item details (Admin)",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Review item not found"},
    },
)
def get_review_detail(
    review_id: str,
    admin: dict = Depends(require_admin),
):
    item = get_review_item_by_id(review_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review item not found",
        )
    data = serialize_review_item(item)
    matched = None
    if item.get("matched_scholarship_id"):
        doc = get_scholarship_by_id(item["matched_scholarship_id"])
        if doc is not None:
            matched = serialize_scholarship(doc)
    data["matched_scholarship"] = matched
    return data


@router.post(
    "/review/{review_id}/approve",
    summary="Approve and optionally publish staged scholarship (Admin)",
    responses={
        400: {"description": "Missing required verified fields or already processed"},
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Review item or backing source not found"},
    },
)
def approve_review(
    review_id: str,
    payload: ReviewApproveRequest,
    admin: dict = Depends(require_admin),
):
    return approve_review_item(
        review_id,
        payload,
        admin_id=str(admin["_id"]),
    )


@router.post(
    "/review/{review_id}/reject",
    response_model=ReviewQueueItemResponse,
    summary="Reject staged scholarship (Admin)",
    responses={
        400: {"description": "Already processed"},
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Review item not found"},
    },
)
def reject_review(
    review_id: str,
    payload: ReviewRejectRequest,
    admin: dict = Depends(require_admin),
):
    return reject_review_item(
        review_id,
        review_notes=payload.review_notes,
        admin_id=str(admin["_id"]),
    )
