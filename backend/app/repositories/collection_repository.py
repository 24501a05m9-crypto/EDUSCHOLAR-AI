from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument

from app.db.mongodb import database

collection_runs_collection = database["collection_runs"]
review_queue_collection = database["scholarship_review_queue"]

# Indexes for collection history
collection_runs_collection.create_index(
    [("started_at", -1)],
    name="collection_run_started_index",
)
collection_runs_collection.create_index(
    [("source_id", 1), ("started_at", -1)],
    name="collection_run_source_started_index",
)
collection_runs_collection.create_index(
    [("status", 1), ("started_at", -1)],
    name="collection_run_status_index",
)

# Indexes for pending review staging queue (prevent flooding duplicate pending entries)
review_queue_collection.create_index(
    [("review_status", 1), ("collected_at", -1)],
    name="review_queue_status_collected_index",
)
review_queue_collection.create_index(
    [("source_id", 1), ("review_status", 1)],
    name="review_queue_source_status_index",
)
review_queue_collection.create_index(
    "dedupe_key",
    unique=True,
    partialFilterExpression={"review_status": "PENDING_REVIEW"},
    name="unique_pending_review_dedupe_key",
)


def serialize_collection_run(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "source_id": doc.get("source_id"),
        "source_name": doc.get("source_name"),
        "trigger_type": doc["trigger_type"],
        "actor_id": doc.get("actor_id"),
        "status": doc["status"],
        "started_at": doc["started_at"],
        "finished_at": doc.get("finished_at"),
        "duration_ms": doc.get("duration_ms"),
        "records_fetched": int(doc.get("records_fetched", 0)),
        "records_staged": int(doc.get("records_staged", 0)),
        "records_updated": int(doc.get("records_updated", 0)),
        "records_skipped": int(doc.get("records_skipped", 0)),
        "records_failed": int(doc.get("records_failed", 0)),
        "duplicates_detected": int(doc.get("duplicates_detected", 0)),
        "errors": list(doc.get("errors") or []),
        "notes": doc.get("notes"),
    }


def create_collection_run(
    *,
    source_id: str | None,
    source_name: str | None,
    trigger_type: str,
    actor_id: str | None = None,
) -> dict:
    now = datetime.now(timezone.utc)
    doc = {
        "source_id": source_id,
        "source_name": source_name,
        "trigger_type": trigger_type,
        "actor_id": actor_id,
        "status": "RUNNING",
        "started_at": now,
        "finished_at": None,
        "duration_ms": None,
        "records_fetched": 0,
        "records_staged": 0,
        "records_updated": 0,
        "records_skipped": 0,
        "records_failed": 0,
        "duplicates_detected": 0,
        "errors": [],
        "notes": None,
    }
    res = collection_runs_collection.insert_one(doc)
    return collection_runs_collection.find_one({"_id": res.inserted_id})


def finalize_collection_run(
    run_id: str,
    *,
    status: str,
    started_at: datetime,
    records_fetched: int = 0,
    records_staged: int = 0,
    records_updated: int = 0,
    records_skipped: int = 0,
    records_failed: int = 0,
    duplicates_detected: int = 0,
    errors: list[str] | None = None,
    notes: str | None = None,
) -> dict | None:
    if not ObjectId.is_valid(run_id):
        return None
    finished_at = datetime.now(timezone.utc)
    start_utc = (
        started_at.replace(tzinfo=timezone.utc)
        if started_at.tzinfo is None
        else started_at
    )
    duration_ms = max(0, int((finished_at - start_utc).total_seconds() * 1000))
    return collection_runs_collection.find_one_and_update(
        {"_id": ObjectId(run_id)},
        {
            "$set": {
                "status": status,
                "finished_at": finished_at,
                "duration_ms": duration_ms,
                "records_fetched": records_fetched,
                "records_staged": records_staged,
                "records_updated": records_updated,
                "records_skipped": records_skipped,
                "records_failed": records_failed,
                "duplicates_detected": duplicates_detected,
                "errors": (errors or [])[:50],
                "notes": notes,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


def get_collection_run_by_id(run_id: str) -> dict | None:
    if not ObjectId.is_valid(run_id):
        return None
    return collection_runs_collection.find_one({"_id": ObjectId(run_id)})


def get_latest_collection_run() -> dict | None:
    return collection_runs_collection.find_one(sort=[("started_at", -1)])


def list_collection_runs(
    *,
    source_id: str | None = None,
    status: str | None = None,
    trigger_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    query: dict[str, Any] = {}
    if source_id:
        query["source_id"] = source_id
    if status:
        query["status"] = status
    if trigger_type:
        query["trigger_type"] = trigger_type
    total = collection_runs_collection.count_documents(query)
    skip = (page - 1) * page_size
    items = list(
        collection_runs_collection.find(query)
        .sort("started_at", -1)
        .skip(skip)
        .limit(page_size)
    )
    return items, total


def serialize_review_item(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "source_id": doc["source_id"],
        "source_name": doc["source_name"],
        "source_url": doc["source_url"],
        "external_id": doc.get("external_id"),
        "dedupe_key": doc["dedupe_key"],
        "collection_run_id": doc.get("collection_run_id"),
        "review_status": doc["review_status"],
        "change_type": doc["change_type"],
        "matched_scholarship_id": doc.get("matched_scholarship_id"),
        "extracted_data": doc.get("extracted_data") or {},
        "validation_issues": list(doc.get("validation_issues") or []),
        "official_evidence_url": doc.get("official_evidence_url"),
        "collected_at": doc["collected_at"],
        "updated_at": doc["updated_at"],
        "reviewed_by": doc.get("reviewed_by"),
        "reviewed_at": doc.get("reviewed_at"),
        "review_notes": doc.get("review_notes"),
    }


def upsert_pending_review_item(
    *,
    dedupe_key: str,
    content_hash: str,
    source_id: str,
    source_name: str,
    source_url: str,
    collection_run_id: str | None,
    change_type: str,
    matched_scholarship_id: str | None,
    extracted_data: dict[str, Any],
    validation_issues: list[str],
    official_evidence_url: str | None,
    external_id: str | None = None,
) -> tuple[str, dict]:
    """
    Insert or update a PENDING_REVIEW item without duplicating entries.
    Returns (outcome, document) where outcome is 'CREATED', 'UPDATED', or 'UNCHANGED'.
    """
    existing = review_queue_collection.find_one(
        {"dedupe_key": dedupe_key, "review_status": "PENDING_REVIEW"}
    )
    now = datetime.now(timezone.utc)

    if existing is not None:
        if existing.get("content_hash") == content_hash:
            return "UNCHANGED", existing
        updated = review_queue_collection.find_one_and_update(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "content_hash": content_hash,
                    "collection_run_id": collection_run_id,
                    "change_type": change_type,
                    "matched_scholarship_id": matched_scholarship_id,
                    "extracted_data": extracted_data,
                    "validation_issues": validation_issues,
                    "official_evidence_url": official_evidence_url,
                    "updated_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        return "UPDATED", updated or existing

    doc = {
        "dedupe_key": dedupe_key,
        "content_hash": content_hash,
        "source_id": source_id,
        "source_name": source_name,
        "source_url": source_url,
        "external_id": external_id,
        "collection_run_id": collection_run_id,
        "review_status": "PENDING_REVIEW",
        "change_type": change_type,
        "matched_scholarship_id": matched_scholarship_id,
        "extracted_data": extracted_data,
        "validation_issues": validation_issues,
        "official_evidence_url": official_evidence_url,
        "collected_at": now,
        "updated_at": now,
        "reviewed_by": None,
        "reviewed_at": None,
        "review_notes": None,
    }
    res = review_queue_collection.insert_one(doc)
    return "CREATED", review_queue_collection.find_one({"_id": res.inserted_id})


def get_review_item_by_id(review_id: str) -> dict | None:
    if not ObjectId.is_valid(review_id):
        return None
    return review_queue_collection.find_one({"_id": ObjectId(review_id)})


def mark_review_item(
    review_id: str,
    *,
    review_status: str,
    reviewed_by: str,
    review_notes: str | None = None,
    matched_scholarship_id: str | None = None,
) -> dict | None:
    if not ObjectId.is_valid(review_id):
        return None
    now = datetime.now(timezone.utc)
    updates: dict[str, Any] = {
        "review_status": review_status,
        "reviewed_by": reviewed_by,
        "reviewed_at": now,
        "updated_at": now,
    }
    if review_notes is not None:
        updates["review_notes"] = review_notes
    if matched_scholarship_id is not None:
        updates["matched_scholarship_id"] = matched_scholarship_id
    return review_queue_collection.find_one_and_update(
        {"_id": ObjectId(review_id), "review_status": "PENDING_REVIEW"},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )


def list_review_items(
    *,
    review_status: str | None = None,
    source_id: str | None = None,
    change_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    query: dict[str, Any] = {}
    if review_status:
        query["review_status"] = review_status
    if source_id:
        query["source_id"] = source_id
    if change_type:
        query["change_type"] = change_type
    total = review_queue_collection.count_documents(query)
    skip = (page - 1) * page_size
    items = list(
        review_queue_collection.find(query)
        .sort("collected_at", -1)
        .skip(skip)
        .limit(page_size)
    )
    return items, total


def count_pending_review_items() -> int:
    return review_queue_collection.count_documents({"review_status": "PENDING_REVIEW"})
