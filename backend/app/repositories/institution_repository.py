
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.mongodb import database


institutions_collection = database["institutions"]

# Prevent duplicate institution names.
institutions_collection.create_index(
    "name_key",
    unique=True,
    name="unique_institution_name",
)


def serialize_institution(institution: dict) -> dict:
    return {
        "id": str(institution["_id"]),
        "name": institution["name"],
        "state": institution["state"],
        "district": institution.get("district"),
        "institution_type": institution.get("institution_type"),
        "website": institution.get("website"),
        "created_at": institution["created_at"],
    }


def create_institution(data: dict):
    now = datetime.now(timezone.utc)

    document = {
        **data,
        "name": data["name"].strip(),
        "name_key": data["name"].strip().casefold(),
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = institutions_collection.insert_one(document)
        return institutions_collection.find_one(
            {"_id": result.inserted_id}
        )
    except DuplicateKeyError:
        return None


def get_all_institutions():
    return list(
        institutions_collection.find().sort("name", 1)
    )


def get_institution_by_id(institution_id: str):
    if not ObjectId.is_valid(institution_id):
        return None

    return institutions_collection.find_one(
        {"_id": ObjectId(institution_id)}
    )


def update_institution(institution_id: str, data: dict):
    if not ObjectId.is_valid(institution_id):
        return None

    if "name" in data:
        data["name"] = data["name"].strip()
        data["name_key"] = data["name"].casefold()

    data["updated_at"] = datetime.now(timezone.utc)

    try:
        result = institutions_collection.update_one(
            {"_id": ObjectId(institution_id)},
            {"$set": data},
        )

        if result.matched_count == 0:
            return None

        return get_institution_by_id(institution_id)

    except DuplicateKeyError:
        return "DUPLICATE"


def delete_institution(institution_id: str):
    if not ObjectId.is_valid(institution_id):
        return False

    result = institutions_collection.delete_one(
        {"_id": ObjectId(institution_id)}
    )

    return result.deleted_count > 0
