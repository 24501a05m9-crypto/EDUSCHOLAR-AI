from datetime import datetime, timezone
import threading
from typing import Any

from bson import ObjectId

from app.db.mongodb import database

ai_knowledge_collection = database["ai_knowledge_documents"]

_INDEX_LOCK = threading.Lock()
_indexes_initialized = False

_INDEX_SPECS: tuple[tuple[list[tuple[str, int]], str], ...] = (
    ([("verification_status", 1), ("is_active", 1)], "ai_kb_verification_active_index"),
    ([("scholarship_id", 1), ("is_active", 1)], "ai_kb_scholarship_active_index"),
    ([("source_id", 1), ("is_active", 1)], "ai_kb_source_active_index"),
    ([("doc_type", 1), ("is_active", 1)], "ai_kb_doctype_active_index"),
    ([("document_key", 1), ("is_active", 1), ("chunk_index", 1)], "ai_kb_document_key_active_index"),
)


def ensure_ai_knowledge_indexes(*, force: bool = False) -> list[str]:
    """
    Explicitly initialize indexes for `ai_knowledge_documents`.

    Safe to call multiple times; skips repeated calls after successful setup
    unless `force=True`. Never runs implicitly at module import time.
    """
    global _indexes_initialized
    if _indexes_initialized and not force:
        return []

    with _INDEX_LOCK:
        if _indexes_initialized and not force:
            return []
        created: list[str] = []
        for keys, name in _INDEX_SPECS:
            created.append(ai_knowledge_collection.create_index(keys, name=name))
        _indexes_initialized = True
        return created


def serialize_knowledge_doc(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "doc_type": doc["doc_type"],
        "title": doc["title"],
        "content": doc["content"],
        "chunk_index": doc["chunk_index"],
        "total_chunks": doc["total_chunks"],
        "scholarship_id": doc.get("scholarship_id"),
        "source_id": doc["source_id"],
        "source_name": doc["source_name"],
        "source_url": doc["source_url"],
        "verification_status": doc.get("verification_status") or "UNVERIFIED",
        "last_verified_at": doc.get("last_verified_at"),
        "is_active": bool(doc.get("is_active", False)),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
    }


def get_active_chunks_by_document_key(document_key: str) -> list[dict]:
    return list(
        ai_knowledge_collection.find(
            {"document_key": document_key, "is_active": True}
        ).sort("chunk_index", 1)
    )


def insert_knowledge_chunks(documents: list[dict]) -> list[dict]:
    if not documents:
        return []
    result = ai_knowledge_collection.insert_many(documents)
    return list(
        ai_knowledge_collection.find({"_id": {"$in": result.inserted_ids}}).sort(
            "chunk_index", 1
        )
    )


def deactivate_chunks_by_document_key(document_key: str) -> int:
    now = datetime.now(timezone.utc)
    result = ai_knowledge_collection.update_many(
        {"document_key": document_key, "is_active": True},
        {"$set": {"is_active": False, "updated_at": now}},
    )
    return int(result.modified_count)


def deactivate_chunk_by_id(doc_id: str) -> dict | None:
    if not ObjectId.is_valid(doc_id):
        return None
    now = datetime.now(timezone.utc)
    result = ai_knowledge_collection.update_one(
        {"_id": ObjectId(doc_id)},
        {"$set": {"is_active": False, "updated_at": now}},
    )
    if result.matched_count == 0:
        return None
    return ai_knowledge_collection.find_one({"_id": ObjectId(doc_id)})


def get_knowledge_doc_by_id(doc_id: str) -> dict | None:
    if not ObjectId.is_valid(doc_id):
        return None
    return ai_knowledge_collection.find_one({"_id": ObjectId(doc_id)})


def list_knowledge_docs(
    *,
    doc_type: str | None = None,
    source_id: str | None = None,
    scholarship_id: str | None = None,
    verification_status: str | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    query: dict[str, Any] = {}
    if doc_type:
        query["doc_type"] = doc_type
    if source_id:
        query["source_id"] = source_id
    if scholarship_id:
        query["scholarship_id"] = scholarship_id
    if verification_status:
        query["verification_status"] = verification_status
    if is_active is not None:
        query["is_active"] = is_active

    total = ai_knowledge_collection.count_documents(query)
    skip = (page - 1) * page_size
    items = list(
        ai_knowledge_collection.find(query)
        .sort([("updated_at", -1), ("chunk_index", 1)])
        .skip(skip)
        .limit(page_size)
    )
    return items, total


def get_verified_active_chunks(
    *,
    doc_types: list[str] | None = None,
    scholarship_id: str | None = None,
    source_id: str | None = None,
) -> list[dict]:
    """Fetch only explicitly VERIFIED and active chunks for RAG retrieval."""
    query: dict[str, Any] = {
        "verification_status": "VERIFIED",
        "is_active": True,
    }
    if doc_types:
        query["doc_type"] = {"$in": doc_types}
    if scholarship_id:
        query["scholarship_id"] = scholarship_id
    if source_id:
        query["source_id"] = source_id

    return list(ai_knowledge_collection.find(query))
