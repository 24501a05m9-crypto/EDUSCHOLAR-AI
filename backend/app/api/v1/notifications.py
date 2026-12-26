from math import ceil
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.dependencies import get_current_user, require_admin
from app.repositories.notification_repository import (
    count_unread_for_user,
    get_or_create_preferences,
    list_email_deliveries,
    list_notifications_for_user,
    mark_all_notifications_read,
    mark_notification_read,
    serialize_email_delivery,
    serialize_notification,
    serialize_preferences,
    update_preferences,
)
from app.schemas.notification import (
    EmailDeliveryStatus,
    MarkAllReadResponse,
    NotificationCategory,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdate,
    NotificationResponse,
    PaginatedNotificationResponse,
    UnreadCountResponse,
)

router = APIRouter()


@router.get(
    "/",
    response_model=PaginatedNotificationResponse,
    summary="List my notifications",
    description="Return paginated in-app notifications for the authenticated user only.",
    responses={401: {"description": "Authentication required"}},
)
def list_my_notifications(
    unread_only: bool = Query(default=False),
    category: Optional[NotificationCategory] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
):
    user_id = str(current_user["_id"])
    items, total, unread_count = list_notifications_for_user(
        user_id,
        unread_only=unread_only,
        category=category.value if category else None,
        page=page,
        page_size=page_size,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return {
        "items": [serialize_notification(item) for item in items],
        "total": total,
        "unread_count": unread_count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get(
    "/unread-count",
    response_model=UnreadCountResponse,
    summary="Get unread notification count",
    description="Return the count of unread in-app notifications for the authenticated user.",
    responses={401: {"description": "Authentication required"}},
)
def get_unread_count(current_user: dict = Depends(get_current_user)):
    return {"unread_count": count_unread_for_user(str(current_user["_id"]))}


@router.put(
    "/read-all",
    response_model=MarkAllReadResponse,
    summary="Mark all notifications as read",
    description="Mark all unread notifications belonging to the authenticated user as read.",
    responses={401: {"description": "Authentication required"}},
)
def read_all_notifications(current_user: dict = Depends(get_current_user)):
    updated = mark_all_notifications_read(str(current_user["_id"]))
    return {"updated_count": updated}


@router.put(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    summary="Mark notification as read",
    description="Mark a single notification belonging to the authenticated user as read.",
    responses={
        401: {"description": "Authentication required"},
        404: {"description": "Notification not found"},
    },
)
def read_notification(
    notification_id: str,
    current_user: dict = Depends(get_current_user),
):
    updated = mark_notification_read(str(current_user["_id"]), notification_id)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    return serialize_notification(updated)


@router.get(
    "/preferences",
    response_model=NotificationPreferencesResponse,
    summary="Get notification preferences",
    description="Return the authenticated user's email and in-app notification preferences.",
    responses={401: {"description": "Authentication required"}},
)
def get_my_preferences(current_user: dict = Depends(get_current_user)):
    user_id = str(current_user["_id"])
    prefs = get_or_create_preferences(user_id)
    return serialize_preferences(prefs, user_id)


@router.put(
    "/preferences",
    response_model=NotificationPreferencesResponse,
    summary="Update notification preferences",
    description="Update global email/in-app toggles and per-category email preferences.",
    responses={
        400: {"description": "No preferences provided"},
        401: {"description": "Authentication required"},
    },
)
def update_my_preferences(
    payload: NotificationPreferencesUpdate,
    current_user: dict = Depends(get_current_user),
):
    user_id = str(current_user["_id"])
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No preference fields provided for update",
        )
    updated = update_preferences(user_id, updates)
    return serialize_preferences(updated, user_id)


@router.get(
    "/admin/deliveries",
    summary="List email delivery logs (Admin)",
    description="Inspect email delivery statuses, retry attempts, and failure reasons.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def admin_list_email_deliveries(
    status_filter: Optional[EmailDeliveryStatus] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    items, total = list_email_deliveries(
        status=status_filter.value if status_filter else None,
        page=page,
        page_size=page_size,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return {
        "items": [serialize_email_delivery(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }
