
import re
from datetime import datetime, time, timezone

from bson import ObjectId

from app.db.mongodb import database


scholarships_collection = database["scholarships"]


# Indexes for scholarship listing and filtering
scholarships_collection.create_index(
    [("is_published", 1), ("is_archived", 1)],
    name="scholarship_status_index",
)

scholarships_collection.create_index(
    "application_deadline",
    name="scholarship_deadline_index",
)

scholarships_collection.create_index(
    [("category", 1), ("education_level", 1), ("state", 1)],
    name="scholarship_filter_index",
)

scholarships_collection.create_index(
    "amount",
    name="scholarship_amount_index",
)

scholarships_collection.create_index(
    "verification_status",
    name="scholarship_verification_index",
)

scholarships_collection.create_index(
    "source_id",
    name="scholarship_source_id_index",
)


def serialize_scholarship(scholarship: dict) -> dict:
    start_date = scholarship.get("application_start_date")
    deadline = scholarship.get("application_deadline")

    return {
        "id": str(scholarship["_id"]),
        "title": scholarship["title"],
        "provider": scholarship["provider"],
        "description": scholarship["description"],
        "amount": scholarship["amount"],
        "category": scholarship.get("category"),
        "education_level": scholarship.get("education_level"),
        "state": scholarship.get("state"),
        "official_url": scholarship.get("official_url"),
        "application_url": scholarship.get("application_url"),
        "application_start_date": (
            start_date.date()
            if isinstance(start_date, datetime)
            else start_date
        ),
        "application_deadline": (
            deadline.date()
            if isinstance(deadline, datetime)
            else deadline
        ),
        "is_published": scholarship.get("is_published", False),
        "is_archived": scholarship.get("is_archived", False),
        "eligibility_criteria": scholarship.get("eligibility_criteria"),
        "verification_status": scholarship.get("verification_status") or "UNVERIFIED",
        "last_verified_at": scholarship.get("last_verified_at"),
        "source_id": scholarship.get("source_id"),
        "required_documents": scholarship.get("required_documents"),
        "application_instructions": scholarship.get("application_instructions"),
        "created_at": scholarship["created_at"],
        "updated_at": scholarship["updated_at"],
    }


def create_scholarship(data: dict):
    now = datetime.now(timezone.utc)
    document = data.copy()

    document.setdefault("is_published", False)
    document.setdefault("is_archived", False)
    if not document.get("verification_status"):
        document["verification_status"] = "UNVERIFIED"

    for field in ("application_start_date", "application_deadline"):
        value = document.get(field)

        if value is not None and not isinstance(value, datetime):
            document[field] = datetime.combine(
                value,
                time.min,
                tzinfo=timezone.utc,
            )

    document["created_at"] = now
    document["updated_at"] = now

    result = scholarships_collection.insert_one(document)

    return scholarships_collection.find_one(
        {"_id": result.inserted_id}
    )


def get_all_scholarships():
    return list(
        scholarships_collection.find().sort("created_at", -1)
    )


def get_scholarship_by_id(scholarship_id: str):
    if not ObjectId.is_valid(scholarship_id):
        return None

    return scholarships_collection.find_one(
        {"_id": ObjectId(scholarship_id)}
    )


def update_scholarship(scholarship_id: str, data: dict):
    if not ObjectId.is_valid(scholarship_id):
        return None

    update_data = data.copy()

    for field in ("application_start_date", "application_deadline"):
        value = update_data.get(field)

        if value is not None and not isinstance(value, datetime):
            update_data[field] = datetime.combine(
                value,
                time.min,
                tzinfo=timezone.utc,
            )

    update_data["updated_at"] = datetime.now(timezone.utc)

    result = scholarships_collection.update_one(
        {"_id": ObjectId(scholarship_id)},
        {"$set": update_data},
    )

    if result.matched_count == 0:
        return None

    return get_scholarship_by_id(scholarship_id)


def delete_scholarship(scholarship_id: str):
    if not ObjectId.is_valid(scholarship_id):
        return False

    result = scholarships_collection.delete_one(
        {"_id": ObjectId(scholarship_id)}
    )

    return result.deleted_count > 0


SORT_FIELD_MAP = {
    "amount": "amount",
    "deadline": "application_deadline",
    "created_at": "created_at",
    "title": "title",
}


def search_scholarships(
    *,
    q: str | None = None,
    provider: str | None = None,
    category: str | None = None,
    education_level: str | None = None,
    state: str | None = None,
    source_url: str | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
    deadline_before: datetime | None = None,
    open_only: bool = False,
    include_unpublished: bool = False,
    include_archived: bool = False,
    is_published: bool | None = None,
    is_archived: bool | None = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    query: dict = {}

    if is_published is not None:
        query["is_published"] = is_published
    elif not include_unpublished:
        query["is_published"] = True

    if is_archived is True:
        query["is_archived"] = True
    elif is_archived is False:
        query["is_archived"] = {"$ne": True}
    elif not include_archived:
        query["is_archived"] = {"$ne": True}

    and_clauses: list[dict] = []
    if q:
        safe_q = re.escape(q)
        and_clauses.append(
            {
                "$or": [
                    {"title": {"$regex": safe_q, "$options": "i"}},
                    {"provider": {"$regex": safe_q, "$options": "i"}},
                ]
            }
        )
    if provider:
        query["provider"] = {"$regex": re.escape(provider), "$options": "i"}
    if category:
        query["category"] = {"$regex": f"^{re.escape(category)}$", "$options": "i"}
    if education_level:
        query["education_level"] = {
            "$regex": f"^{re.escape(education_level)}$",
            "$options": "i",
        }
    if state:
        query["state"] = {"$regex": f"^{re.escape(state)}$", "$options": "i"}
    if source_url:
        safe_url = re.escape(source_url.strip())
        and_clauses.append(
            {
                "$or": [
                    {"official_url": {"$regex": safe_url, "$options": "i"}},
                    {"application_url": {"$regex": safe_url, "$options": "i"}},
                ]
            }
        )

    if min_amount is not None or max_amount is not None:
        amount_filter: dict = {}
        if min_amount is not None:
            amount_filter["$gte"] = min_amount
        if max_amount is not None:
            amount_filter["$lte"] = max_amount
        query["amount"] = amount_filter

    now = datetime.now(timezone.utc)
    today_start_utc = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    if deadline_before is not None:
        query.setdefault("application_deadline", {})["$lte"] = deadline_before
    if open_only:
        # Deadlines stored at 00:00 UTC represent the full calendar day.
        query.setdefault("application_deadline", {})["$gte"] = today_start_utc
        and_clauses.append(
            {
                "$or": [
                    {"application_start_date": None},
                    {"application_start_date": {"$exists": False}},
                    {"application_start_date": {"$lte": now}},
                ]
            }
        )

    if and_clauses:
        query["$and"] = and_clauses

    total = scholarships_collection.count_documents(query)
    sort_field = SORT_FIELD_MAP.get(sort_by, "created_at")
    direction = 1 if sort_order == "asc" else -1
    skip = (page - 1) * page_size

    cursor = (
        scholarships_collection.find(query)
        .sort(sort_field, direction)
        .skip(skip)
        .limit(page_size)
    )
    return list(cursor), total
