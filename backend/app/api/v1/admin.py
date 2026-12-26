import re
from datetime import date, datetime, time, timezone
from math import ceil
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.core.dependencies import require_admin
from app.services.notification_service import (
    notify_account_event,
    notify_application_status_change,
)
from app.db.mongodb import database
from app.repositories.application_repository import (
    get_all_applications,
    serialize_application,
    update_application_status,
)
from app.repositories.audit_repository import (
    create_audit_log,
    query_audit_logs,
    serialize_audit_log,
)
from app.repositories.user_repository import get_user_by_id
from app.schemas.application import (
    ApplicationResponse,
    ApplicationStatus,
    ApplicationStatusUpdate,
)
from app.schemas.user import UserRole

router = APIRouter()

users_collection = database["users"]
students_collection = database["students"]
institutions_collection = database["institutions"]
scholarships_collection = database["scholarships"]
applications_collection = database["applications"]


class UserStatusUpdate(BaseModel):
    is_active: bool


def _serialize_admin_user(user: dict) -> dict:
    return {
        "id": str(user["_id"]),
        "email": user["email"],
        "full_name": user.get("full_name"),
        "role": user.get("role", "STUDENT"),
        "is_active": user.get("is_active", True),
        "created_at": user.get("created_at"),
        "updated_at": user.get("updated_at"),
    }


@router.get(
    "/users",
    summary="List all users (Admin)",
    description="List registered users with optional search, role, and active-status filters and pagination. Sensitive fields are excluded.",
)
def list_users(
    q: Optional[str] = Query(default=None, min_length=1, max_length=200, description="Search by name or email"),
    role: Optional[UserRole] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    query: dict = {}
    if q:
        safe_q = re.escape(q.strip())
        query["$or"] = [
            {"full_name": {"$regex": safe_q, "$options": "i"}},
            {"email": {"$regex": safe_q, "$options": "i"}},
        ]
    if role is not None:
        query["role"] = role.value
    if is_active is not None:
        query["is_active"] = is_active

    total = users_collection.count_documents(query)
    skip = (page - 1) * page_size
    users = list(
        users_collection.find(query).sort("created_at", -1).skip(skip).limit(page_size)
    )
    return {
        "items": [_serialize_admin_user(u) for u in users],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": ceil(total / page_size) if total > 0 else 0,
    }


@router.get(
    "/users/{user_id}",
    summary="Get user details (Admin)",
    description="Retrieve non-sensitive details for a specific user.",
)
def get_user_details(
    user_id: str,
    admin: dict = Depends(require_admin),
):
    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    data = _serialize_admin_user(user)
    student = students_collection.find_one({"user_id": user_id}, {"_id": 1})
    data["has_student_profile"] = student is not None
    return data


@router.put(
    "/users/{user_id}/status",
    summary="Activate or deactivate user (Admin)",
    description="Enable or disable a user account and record an audit log.",
)
def update_user_status(
    user_id: str,
    payload: UserStatusUpdate,
    background_tasks: BackgroundTasks,
    admin: dict = Depends(require_admin),
):
    if not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if str(admin["_id"]) == user_id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own admin account",
        )

    result = users_collection.update_one(
        {"_id": ObjectId(user_id)},
        {
            "$set": {
                "is_active": payload.is_active,
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )
    if result.matched_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    updated = get_user_by_id(user_id)
    create_audit_log(
        actor_id=str(admin["_id"]),
        action="USER_STATUS_UPDATED",
        entity_type="USER",
        entity_id=user_id,
        metadata={"is_active": payload.is_active},
    )
    now_key = datetime.now(timezone.utc).isoformat()
    status_word = "reactivated" if payload.is_active else "deactivated"
    background_tasks.add_task(
        notify_account_event,
        user_id=user_id,
        title=f"Account {status_word.title()}",
        message=f"Your EduScholar AI account has been {status_word} by an administrator.",
        event_key=f"status:{status_word}:{now_key}",
        link="/login",
    )
    return _serialize_admin_user(updated)


@router.get(
    "/applications/",
    summary="List all applications (Admin)",
    description="List scholarship applications with optional status, scholarship, and student filters.",
)
def admin_list_applications(
    status_filter: Optional[ApplicationStatus] = Query(default=None, alias="status"),
    scholarship_id: Optional[str] = Query(default=None),
    student_id: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    skip = (page - 1) * page_size
    items, total = get_all_applications(
        status_filter=status_filter.value if status_filter else None,
        scholarship_id=scholarship_id,
        student_id=student_id,
        skip=skip,
        limit=page_size,
    )
    return {
        "items": [serialize_application(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": ceil(total / page_size) if total > 0 else 0,
    }


@router.put(
    "/applications/{application_id}/status",
    response_model=ApplicationResponse,
    summary="Update application status (Admin)",
    description="Update an application's review status and administrative remarks.",
)
def admin_update_application_status(
    application_id: str,
    payload: ApplicationStatusUpdate,
    background_tasks: BackgroundTasks,
    admin: dict = Depends(require_admin),
):
    updated = update_application_status(
        application_id=application_id,
        new_status=payload.status,
        admin_remarks=payload.admin_remarks,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    create_audit_log(
        actor_id=str(admin["_id"]),
        action="APPLICATION_STATUS_UPDATED",
        entity_type="APPLICATION",
        entity_id=application_id,
        metadata={"status": payload.status.value},
    )
    background_tasks.add_task(
        notify_application_status_change,
        application=updated,
        new_status=payload.status.value,
        admin_remarks=payload.admin_remarks,
    )
    return serialize_application(updated)


@router.get(
    "/stats",
    summary="Platform statistics (Admin)",
    description="View aggregate counts of users, students, institutions, scholarships, and applications.",
)
def get_platform_stats(
    admin: dict = Depends(require_admin),
):
    app_status_counts = {}
    for st in ApplicationStatus:
        app_status_counts[st.value] = applications_collection.count_documents(
            {"status": st.value}
        )

    total_users = users_collection.count_documents({})
    active_users = users_collection.count_documents({"is_active": True})
    inactive_users = users_collection.count_documents({"is_active": False})
    student_users = users_collection.count_documents({"role": UserRole.STUDENT.value})
    admin_users = users_collection.count_documents({"role": UserRole.ADMIN.value})

    total_scholarships = scholarships_collection.count_documents({})
    published_scholarships = scholarships_collection.count_documents(
        {"is_published": True, "is_archived": {"$ne": True}}
    )
    unpublished_scholarships = scholarships_collection.count_documents(
        {"is_published": {"$ne": True}, "is_archived": {"$ne": True}}
    )
    archived_scholarships = scholarships_collection.count_documents(
        {"is_archived": True}
    )

    return {
        "users": total_users,
        "active_users": active_users,
        "inactive_users": inactive_users,
        "users_by_role": {
            "STUDENT": student_users,
            "ADMIN": admin_users,
        },
        "students": students_collection.count_documents({}),
        "institutions": institutions_collection.count_documents({}),
        "scholarships": {
            "total": total_scholarships,
            "published": published_scholarships,
            "unpublished": unpublished_scholarships,
            "archived": archived_scholarships,
        },
        "applications": {
            "total": applications_collection.count_documents({}),
            "pending": (
                app_status_counts.get(ApplicationStatus.SUBMITTED.value, 0)
                + app_status_counts.get(ApplicationStatus.UNDER_REVIEW.value, 0)
            ),
            "by_status": app_status_counts,
        },
    }


@router.get(
    "/audit-logs",
    summary="List audit logs (Admin)",
    description="Query append-only audit logs with optional actor, action, entity type, and date-range filters.",
)
def list_audit_logs(
    actor_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    entity_type: Optional[str] = Query(default=None),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    start_dt = (
        datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        if start_date
        else None
    )
    end_dt = (
        datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        if end_date
        else None
    )
    items, total = query_audit_logs(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        start_date=start_dt,
        end_date=end_dt,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [serialize_audit_log(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": ceil(total / page_size) if total > 0 else 0,
    }
