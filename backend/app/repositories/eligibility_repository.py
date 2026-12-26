from datetime import datetime, timezone
from bson import ObjectId

from app.db.mongodb import database

eligibility_results_collection = database["eligibility_results"]

eligibility_results_collection.create_index(
    [("student_id", 1), ("created_at", -1)],
    name="eligibility_student_created_index",
)
eligibility_results_collection.create_index(
    [("student_id", 1), ("scholarship_id", 1)],
    name="eligibility_student_scholarship_index",
)


def serialize_eligibility_result(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "student_id": doc["student_id"],
        "scholarship_id": doc["scholarship_id"],
        "status": doc["status"],
        "eligible": doc.get("eligible"),
        "matched_rules": doc.get("matched_rules", []),
        "failed_rules": doc.get("failed_rules", []),
        "missing_fields": doc.get("missing_fields", []),
        "rule_results": doc.get("rule_results", []),
        "explanation": doc["explanation"],
        "disclaimer": doc.get(
            "disclaimer",
            "This is an automated preliminary assessment. Final eligibility is determined by the scholarship provider.",
        ),
        "created_at": doc["created_at"],
    }


def save_eligibility_result(data: dict) -> dict:
    document = data.copy()
    document["created_at"] = datetime.now(timezone.utc)
    result = eligibility_results_collection.insert_one(document)
    return eligibility_results_collection.find_one({"_id": result.inserted_id})


def get_eligibility_results_for_student(student_id: str) -> list[dict]:
    return list(
        eligibility_results_collection.find({"student_id": student_id}).sort(
            "created_at", -1
        )
    )


def get_eligibility_result_by_id(result_id: str) -> dict | None:
    if not ObjectId.is_valid(result_id):
        return None
    return eligibility_results_collection.find_one({"_id": ObjectId(result_id)})
