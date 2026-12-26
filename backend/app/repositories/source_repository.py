import re
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.mongodb import database

sources_collection = database["scholarship_sources"]

sources_collection.create_index(
    "name_key",
    unique=True,
    name="unique_source_name",
)
sources_collection.create_index(
    "url_key",
    unique=True,
    name="unique_source_url",
)
sources_collection.create_index(
    [("category", 1), ("state", 1), ("status", 1), ("verification_status", 1)],
    name="source_filter_index",
)
sources_collection.create_index(
    [("created_at", -1)],
    name="source_created_at_index",
)


def _normalize_url_key(url: str) -> str:
    return url.strip().rstrip("/").casefold()


def serialize_source(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "name": doc["name"],
        "official_url": doc["official_url"],
        "organization": doc["organization"],
        "category": doc["category"],
        "state": doc.get("state"),
        "description": doc.get("description"),
        "collection_method": doc.get("collection_method", "MANUAL_IMPORT"),
        "status": doc.get("status", "ACTIVE"),
        "verification_status": doc.get("verification_status", "UNVERIFIED"),
        "last_checked_at": doc.get("last_checked_at"),
        "last_successful_collection_at": doc.get("last_successful_collection_at"),
        "auto_collect_enabled": bool(doc.get("auto_collect_enabled", False)),
        "consecutive_failures": int(doc.get("consecutive_failures", 0)),
        "last_error": doc.get("last_error"),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
        "admin_notes": doc.get("admin_notes"),
    }


def _duplicate_reason(err: DuplicateKeyError) -> str:
    msg = str(err)
    if "unique_source_url" in msg or "url_key" in msg:
        return "DUPLICATE_URL"
    return "DUPLICATE_NAME"


def create_source(data: dict) -> dict | str:
    now = datetime.now(timezone.utc)
    name = data["name"].strip()
    official_url = data["official_url"].strip()

    document = {
        "name": name,
        "name_key": name.casefold(),
        "official_url": official_url,
        "url_key": _normalize_url_key(official_url),
        "organization": data["organization"].strip(),
        "category": data["category"],
        "state": data.get("state"),
        "description": data.get("description"),
        "collection_method": data.get("collection_method", "MANUAL_IMPORT"),
        "status": data.get("status", "ACTIVE"),
        "verification_status": data.get("verification_status", "UNVERIFIED"),
        "last_checked_at": None,
        "last_successful_collection_at": None,
        "auto_collect_enabled": bool(data.get("auto_collect_enabled", False)),
        "consecutive_failures": 0,
        "last_error": None,
        "admin_notes": data.get("admin_notes"),
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = sources_collection.insert_one(document)
        return sources_collection.find_one({"_id": result.inserted_id})
    except DuplicateKeyError as err:
        return _duplicate_reason(err)


def list_sources(
    *,
    q: str | None = None,
    source_url: str | None = None,
    category: str | None = None,
    state: str | None = None,
    status: str | None = None,
    verification_status: str | None = None,
    collection_method: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    query: dict = {}

    if q:
        safe_q = re.escape(q.strip())
        query["$or"] = [
            {"name": {"$regex": safe_q, "$options": "i"}},
            {"organization": {"$regex": safe_q, "$options": "i"}},
            {"official_url": {"$regex": safe_q, "$options": "i"}},
        ]
    if source_url:
        query["official_url"] = {"$regex": re.escape(source_url.strip()), "$options": "i"}
    if category:
        query["category"] = category
    if state:
        query["state"] = {"$regex": f"^{re.escape(state.strip())}$", "$options": "i"}
    if status:
        query["status"] = status
    if verification_status:
        query["verification_status"] = verification_status
    if collection_method:
        query["collection_method"] = collection_method

    total = sources_collection.count_documents(query)
    skip = (page - 1) * page_size
    items = list(
        sources_collection.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(page_size)
    )
    return items, total


def get_source_by_id(source_id: str) -> dict | None:
    if not ObjectId.is_valid(source_id):
        return None
    return sources_collection.find_one({"_id": ObjectId(source_id)})


def update_source(source_id: str, data: dict) -> dict | str | None:
    if not ObjectId.is_valid(source_id):
        return None

    update_fields = data.copy()
    if "name" in update_fields and update_fields["name"] is not None:
        update_fields["name"] = update_fields["name"].strip()
        update_fields["name_key"] = update_fields["name"].casefold()
    if "official_url" in update_fields and update_fields["official_url"] is not None:
        update_fields["official_url"] = update_fields["official_url"].strip()
        update_fields["url_key"] = _normalize_url_key(update_fields["official_url"])
    if "organization" in update_fields and update_fields["organization"] is not None:
        update_fields["organization"] = update_fields["organization"].strip()

    update_fields["updated_at"] = datetime.now(timezone.utc)

    try:
        result = sources_collection.update_one(
            {"_id": ObjectId(source_id)},
            {"$set": update_fields},
        )
        if result.matched_count == 0:
            return None
        return get_source_by_id(source_id)
    except DuplicateKeyError as err:
        return _duplicate_reason(err)


def delete_source(source_id: str) -> bool:
    if not ObjectId.is_valid(source_id):
        return False
    result = sources_collection.delete_one({"_id": ObjectId(source_id)})
    return result.deleted_count > 0
