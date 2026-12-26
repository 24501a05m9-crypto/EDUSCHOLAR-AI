from datetime import datetime, timezone

from pymongo import ReturnDocument

from app.db.mongodb import database

ai_recommendations_collection = database["ai_recommendations"]

# Strictly one cached recommendation snapshot per student (prevents duplicates).
ai_recommendations_collection.create_index(
    "student_id",
    unique=True,
    name="unique_ai_recommendation_student",
)
ai_recommendations_collection.create_index(
    "user_id",
    name="ai_recommendation_user_index",
)


def get_cached_recommendations(student_id: str) -> dict | None:
    return ai_recommendations_collection.find_one({"student_id": student_id})


def upsert_cached_recommendations(
    *,
    student_id: str,
    user_id: str,
    generated_at: datetime,
    profile_updated_at: datetime | None,
    catalog_fingerprint: str,
    computed_date_ist: str,
    disclaimer: str,
    items: list[dict],
) -> dict:
    doc = {
        "student_id": student_id,
        "user_id": user_id,
        "generated_at": generated_at,
        "profile_updated_at": profile_updated_at,
        "catalog_fingerprint": catalog_fingerprint,
        "computed_date_ist": computed_date_ist,
        "disclaimer": disclaimer,
        "items": items,
        "updated_at": datetime.now(timezone.utc),
    }
    return ai_recommendations_collection.find_one_and_update(
        {"student_id": student_id},
        {"$set": doc},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
