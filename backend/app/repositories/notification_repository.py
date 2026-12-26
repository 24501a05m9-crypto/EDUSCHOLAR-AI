from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.config import settings
from app.db.mongodb import database
from app.schemas.notification import EmailDeliveryStatus, NotificationCategory

notifications_collection = database["notifications"]
preferences_collection = database["notification_preferences"]
email_deliveries_collection = database["email_deliveries"]
scheduler_locks_collection = database["scheduler_locks"]

# Indexes for notifications
notifications_collection.create_index(
    [("user_id", 1), ("created_at", -1)],
    name="notification_user_created_index",
)
notifications_collection.create_index(
    [("user_id", 1), ("is_read", 1)],
    name="notification_user_read_index",
)
notifications_collection.create_index(
    "idempotency_key",
    unique=True,
    name="unique_notification_idempotency_key",
)

# Indexes for notification preferences (one document per user)
preferences_collection.create_index(
    "user_id",
    unique=True,
    name="unique_notification_pref_user",
)

# Indexes for email delivery queue & tracking
email_deliveries_collection.create_index(
    "idempotency_key",
    unique=True,
    name="unique_email_idempotency_key",
)
email_deliveries_collection.create_index(
    [("status", 1), ("next_retry_at", 1)],
    name="email_retry_queue_index",
)
email_deliveries_collection.create_index(
    [("notification_id", 1)],
    name="email_notification_id_index",
)

# Indexes for distributed scheduler lease lock
scheduler_locks_collection.create_index(
    "lock_name",
    unique=True,
    name="unique_scheduler_lock_name",
)


def default_category_prefs() -> dict[str, bool]:
    return {cat.value: True for cat in NotificationCategory}


def serialize_preferences(doc: dict | None, user_id: str) -> dict:
    if not doc:
        return {
            "user_id": user_id,
            "email_enabled": True,
            "in_app_enabled": True,
            "categories": default_category_prefs(),
            "updated_at": None,
        }
    merged_categories = default_category_prefs()
    merged_categories.update(doc.get("categories") or {})
    return {
        "user_id": doc["user_id"],
        "email_enabled": bool(doc.get("email_enabled", True)),
        "in_app_enabled": bool(doc.get("in_app_enabled", True)),
        "categories": merged_categories,
        "updated_at": doc.get("updated_at"),
    }


def get_or_create_preferences(user_id: str) -> dict:
    existing = preferences_collection.find_one({"user_id": user_id})
    if existing:
        return existing

    now = datetime.now(timezone.utc)
    doc = {
        "user_id": user_id,
        "email_enabled": True,
        "in_app_enabled": True,
        "categories": default_category_prefs(),
        "created_at": now,
        "updated_at": now,
    }
    try:
        preferences_collection.insert_one(doc)
        return doc
    except DuplicateKeyError:
        return preferences_collection.find_one({"user_id": user_id}) or doc


def update_preferences(user_id: str, updates: dict[str, Any]) -> dict:
    current = get_or_create_preferences(user_id)
    now = datetime.now(timezone.utc)
    set_fields: dict[str, Any] = {"updated_at": now}

    if "email_enabled" in updates and updates["email_enabled"] is not None:
        set_fields["email_enabled"] = bool(updates["email_enabled"])
    if "in_app_enabled" in updates and updates["in_app_enabled"] is not None:
        set_fields["in_app_enabled"] = bool(updates["in_app_enabled"])
    if "categories" in updates and updates["categories"] is not None:
        merged = default_category_prefs()
        merged.update(current.get("categories") or {})
        merged.update(updates["categories"])
        set_fields["categories"] = merged

    updated = preferences_collection.find_one_and_update(
        {"user_id": user_id},
        {"$set": set_fields},
        return_document=ReturnDocument.AFTER,
    )
    return updated or current


def serialize_notification(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "user_id": doc["user_id"],
        "category": doc["category"],
        "title": doc["title"],
        "message": doc["message"],
        "link": doc.get("link"),
        "scholarship_id": doc.get("scholarship_id"),
        "application_id": doc.get("application_id"),
        "is_read": bool(doc.get("is_read", False)),
        "read_at": doc.get("read_at"),
        "created_at": doc["created_at"],
        "email_status": doc.get("email_status"),
    }


def create_notification(
    *,
    user_id: str,
    category: str,
    title: str,
    message: str,
    idempotency_key: str,
    link: str | None = None,
    scholarship_id: str | None = None,
    application_id: str | None = None,
    email_status: str | None = None,
) -> dict | None:
    """Insert a notification idempotently. Returns None if duplicate."""
    now = datetime.now(timezone.utc)
    doc = {
        "user_id": user_id,
        "category": category,
        "title": title,
        "message": message,
        "link": link,
        "scholarship_id": scholarship_id,
        "application_id": application_id,
        "is_read": False,
        "read_at": None,
        "idempotency_key": idempotency_key,
        "email_status": email_status,
        "created_at": now,
    }
    try:
        result = notifications_collection.insert_one(doc)
        return notifications_collection.find_one({"_id": result.inserted_id})
    except DuplicateKeyError:
        return None


def list_notifications_for_user(
    user_id: str,
    *,
    unread_only: bool = False,
    category: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int, int]:
    query: dict[str, Any] = {"user_id": user_id}
    if unread_only:
        query["is_read"] = False
    if category:
        query["category"] = category

    total = notifications_collection.count_documents(query)
    unread_count = notifications_collection.count_documents(
        {"user_id": user_id, "is_read": False}
    )
    skip = (page - 1) * page_size
    items = list(
        notifications_collection.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(page_size)
    )
    return items, total, unread_count


def count_unread_for_user(user_id: str) -> int:
    return notifications_collection.count_documents(
        {"user_id": user_id, "is_read": False}
    )


def mark_notification_read(user_id: str, notification_id: str) -> dict | None:
    if not ObjectId.is_valid(notification_id):
        return None
    now = datetime.now(timezone.utc)
    return notifications_collection.find_one_and_update(
        {"_id": ObjectId(notification_id), "user_id": user_id},
        {"$set": {"is_read": True, "read_at": now}},
        return_document=ReturnDocument.AFTER,
    )


def mark_all_notifications_read(user_id: str) -> int:
    now = datetime.now(timezone.utc)
    result = notifications_collection.update_many(
        {"user_id": user_id, "is_read": False},
        {"$set": {"is_read": True, "read_at": now}},
    )
    return int(result.modified_count)


def set_notification_email_status(notification_id: str, email_status: str) -> None:
    if not ObjectId.is_valid(notification_id):
        return
    notifications_collection.update_one(
        {"_id": ObjectId(notification_id)},
        {"$set": {"email_status": email_status}},
    )


def serialize_email_delivery(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "notification_id": doc["notification_id"],
        "user_id": doc["user_id"],
        "recipient_email": doc["recipient_email"],
        "category": doc["category"],
        "subject": doc["subject"],
        "status": doc["status"],
        "attempts": int(doc.get("attempts", 0)),
        "max_attempts": int(doc.get("max_attempts", settings.EMAIL_MAX_RETRIES)),
        "last_error": doc.get("last_error"),
        "next_retry_at": doc.get("next_retry_at"),
        "sent_at": doc.get("sent_at"),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
    }


def enqueue_email_delivery(
    *,
    notification_id: str,
    user_id: str,
    recipient_email: str,
    category: str,
    subject: str,
    text_body: str,
    html_body: str,
    idempotency_key: str,
    status: str = EmailDeliveryStatus.PENDING.value,
    last_error: str | None = None,
) -> dict | None:
    now = datetime.now(timezone.utc)
    doc = {
        "notification_id": notification_id,
        "user_id": user_id,
        "recipient_email": recipient_email,
        "category": category,
        "subject": subject,
        "text_body": text_body,
        "html_body": html_body,
        "status": status,
        "attempts": 0,
        "max_attempts": max(1, settings.EMAIL_MAX_RETRIES),
        "last_error": last_error,
        "next_retry_at": now if status == EmailDeliveryStatus.PENDING.value else None,
        "sent_at": None,
        "idempotency_key": idempotency_key,
        "created_at": now,
        "updated_at": now,
    }
    try:
        res = email_deliveries_collection.insert_one(doc)
        return email_deliveries_collection.find_one({"_id": res.inserted_id})
    except DuplicateKeyError:
        return None


def get_due_email_deliveries(limit: int = 25) -> list[dict]:
    now = datetime.now(timezone.utc)
    return list(
        email_deliveries_collection.find(
            {
                "status": {
                    "$in": [
                        EmailDeliveryStatus.PENDING.value,
                        EmailDeliveryStatus.RETRYING.value,
                    ]
                },
                "next_retry_at": {"$lte": now},
            }
        )
        .sort("next_retry_at", 1)
        .limit(limit)
    )


def update_email_delivery(delivery_id: str, fields: dict[str, Any]) -> dict | None:
    if not ObjectId.is_valid(delivery_id):
        return None
    fields["updated_at"] = datetime.now(timezone.utc)
    return email_deliveries_collection.find_one_and_update(
        {"_id": ObjectId(delivery_id)},
        {"$set": fields},
        return_document=ReturnDocument.AFTER,
    )


def list_email_deliveries(
    *,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    query: dict[str, Any] = {}
    if status:
        query["status"] = status
    total = email_deliveries_collection.count_documents(query)
    skip = (page - 1) * page_size
    items = list(
        email_deliveries_collection.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(page_size)
    )
    return items, total


def acquire_scheduler_lock(
    lock_name: str,
    owner_id: str,
    lease_seconds: int = 55,
) -> bool:
    """Acquire or renew a MongoDB lease lock so multiple workers never duplicate jobs."""
    now = datetime.now(timezone.utc)
    lease_until = now + timedelta(seconds=lease_seconds)
    try:
        doc = scheduler_locks_collection.find_one_and_update(
            {
                "lock_name": lock_name,
                "$or": [
                    {"lease_until": {"$lte": now}},
                    {"owner_id": owner_id},
                ],
            },
            {
                "$set": {
                    "owner_id": owner_id,
                    "lease_until": lease_until,
                    "updated_at": now,
                },
                "$setOnInsert": {"lock_name": lock_name},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return doc is not None and doc.get("owner_id") == owner_id
    except DuplicateKeyError:
        return False


def release_scheduler_lock(lock_name: str, owner_id: str) -> None:
    scheduler_locks_collection.update_one(
        {"lock_name": lock_name, "owner_id": owner_id},
        {"$set": {"lease_until": datetime.now(timezone.utc)}},
    )
