from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError

from app.db.mongodb import database

saved_scholarships_collection = database["saved_scholarships"]

saved_scholarships_collection.create_index(
    [("student_id", 1), ("scholarship_id", 1)],
    unique=True,
    name="unique_saved_scholarship",
)


def serialize_saved_scholarship(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "student_id": doc["student_id"],
        "scholarship_id": doc["scholarship_id"],
        "created_at": doc["created_at"],
    }


def save_scholarship(student_id: str, scholarship_id: str) -> dict | None:
    document = {
        "student_id": student_id,
        "scholarship_id": scholarship_id,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        result = saved_scholarships_collection.insert_one(document)
        return saved_scholarships_collection.find_one({"_id": result.inserted_id})
    except DuplicateKeyError:
        return None


def get_saved_scholarships(student_id: str) -> list[dict]:
    return list(
        saved_scholarships_collection.find({"student_id": student_id}).sort(
            "created_at", -1
        )
    )


def is_scholarship_saved(student_id: str, scholarship_id: str) -> bool:
    return (
        saved_scholarships_collection.find_one(
            {"student_id": student_id, "scholarship_id": scholarship_id}
        )
        is not None
    )


def remove_saved_scholarship(student_id: str, scholarship_id: str) -> bool:
    result = saved_scholarships_collection.delete_one(
        {"student_id": student_id, "scholarship_id": scholarship_id}
    )
    return result.deleted_count > 0
