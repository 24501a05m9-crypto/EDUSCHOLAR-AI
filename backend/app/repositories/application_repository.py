from datetime import datetime, timezone
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.mongodb import database
from app.schemas.application import ApplicationStatus

applications_collection = database["applications"]

applications_collection.create_index(
    [("student_id", 1), ("scholarship_id", 1)],
    unique=True,
    name="unique_student_application",
)
applications_collection.create_index(
    [("status", 1), ("submitted_at", -1)],
    name="application_status_submitted_index",
)


def serialize_application(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "student_id": doc["student_id"],
        "scholarship_id": doc["scholarship_id"],
        "status": doc["status"],
        "statement": doc.get("statement"),
        "admin_remarks": doc.get("admin_remarks"),
        "submitted_at": doc["submitted_at"],
        "updated_at": doc["updated_at"],
        "reviewed_at": doc.get("reviewed_at"),
        "withdrawn_at": doc.get("withdrawn_at"),
    }


def create_application(
    student_id: str,
    scholarship_id: str,
    statement: str | None = None,
) -> dict | None:
    now = datetime.now(timezone.utc)
    document = {
        "student_id": student_id,
        "scholarship_id": scholarship_id,
        "status": ApplicationStatus.SUBMITTED.value,
        "statement": statement,
        "admin_remarks": None,
        "submitted_at": now,
        "updated_at": now,
        "reviewed_at": None,
        "withdrawn_at": None,
    }
    try:
        result = applications_collection.insert_one(document)
        return applications_collection.find_one({"_id": result.inserted_id})
    except DuplicateKeyError:
        return None


def get_applications_by_student(student_id: str) -> list[dict]:
    return list(
        applications_collection.find({"student_id": student_id}).sort(
            "submitted_at", -1
        )
    )


def get_application_by_id(application_id: str) -> dict | None:
    if not ObjectId.is_valid(application_id):
        return None
    return applications_collection.find_one({"_id": ObjectId(application_id)})


def get_all_applications(
    status_filter: str | None = None,
    scholarship_id: str | None = None,
    student_id: str | None = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[dict], int]:
    query: dict = {}
    if status_filter:
        query["status"] = status_filter
    if scholarship_id:
        query["scholarship_id"] = scholarship_id
    if student_id:
        query["student_id"] = student_id

    total = applications_collection.count_documents(query)
    items = list(
        applications_collection.find(query)
        .sort("submitted_at", -1)
        .skip(skip)
        .limit(limit)
    )
    return items, total


def update_application_status(
    application_id: str,
    new_status: ApplicationStatus,
    admin_remarks: str | None = None,
) -> dict | None:
    if not ObjectId.is_valid(application_id):
        return None

    now = datetime.now(timezone.utc)
    update_fields: dict = {
        "status": new_status.value,
        "updated_at": now,
    }
    if admin_remarks is not None:
        update_fields["admin_remarks"] = admin_remarks
    if new_status in (
        ApplicationStatus.UNDER_REVIEW,
        ApplicationStatus.APPROVED,
        ApplicationStatus.REJECTED,
    ):
        update_fields["reviewed_at"] = now
    if new_status == ApplicationStatus.WITHDRAWN:
        update_fields["withdrawn_at"] = now

    result = applications_collection.update_one(
        {"_id": ObjectId(application_id)},
        {"$set": update_fields},
    )
    if result.matched_count == 0:
        return None
    return get_application_by_id(application_id)
