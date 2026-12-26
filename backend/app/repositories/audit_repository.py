from datetime import datetime, timezone
from typing import Any

from app.db.mongodb import database

audit_logs_collection = database["audit_logs"]

audit_logs_collection.create_index(
    [("timestamp", -1)],
    name="audit_timestamp_index",
)
audit_logs_collection.create_index(
    [("actor_id", 1), ("action", 1), ("entity_type", 1)],
    name="audit_filter_index",
)


def serialize_audit_log(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "actor_id": doc["actor_id"],
        "action": doc["action"],
        "entity_type": doc["entity_type"],
        "entity_id": doc.get("entity_id"),
        "metadata": doc.get("metadata") or {},
        "timestamp": doc["timestamp"],
    }


def create_audit_log(
    *,
    actor_id: str,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict:
    document = {
        "actor_id": actor_id,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "metadata": metadata or {},
        "timestamp": datetime.now(timezone.utc),
    }
    result = audit_logs_collection.insert_one(document)
    return audit_logs_collection.find_one({"_id": result.inserted_id})


def query_audit_logs(
    *,
    actor_id: str | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    query: dict = {}
    if actor_id:
        query["actor_id"] = actor_id
    if action:
        query["action"] = action
    if entity_type:
        query["entity_type"] = entity_type
    if start_date is not None or end_date is not None:
        ts_filter: dict = {}
        if start_date is not None:
            ts_filter["$gte"] = start_date
        if end_date is not None:
            ts_filter["$lte"] = end_date
        query["timestamp"] = ts_filter

    total = audit_logs_collection.count_documents(query)
    skip = (page - 1) * page_size
    items = list(
        audit_logs_collection.find(query)
        .sort("timestamp", -1)
        .skip(skip)
        .limit(page_size)
    )
    return items, total
