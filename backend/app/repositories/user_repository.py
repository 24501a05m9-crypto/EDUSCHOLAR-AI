
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.mongodb import database


users_collection = database["users"]

users_collection.create_index(
    [("email", 1)],
    unique=True,
    name="unique_user_email",
)


def create_user(
    full_name: str,
    email: str,
    hashed_password: str,
    role: str = "STUDENT",
):
    now = datetime.now(timezone.utc)

    user_document = {
        "full_name": full_name.strip(),
        "email": email.strip().lower(),
        "hashed_password": hashed_password,
        "role": role,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = users_collection.insert_one(user_document)
        return users_collection.find_one({"_id": result.inserted_id})

    except DuplicateKeyError:
        return None


def get_user_by_email(email: str):
    return users_collection.find_one({
        "email": email.strip().lower()
    })


def get_user_by_id(user_id: str):
    if not ObjectId.is_valid(user_id):
        return None

    return users_collection.find_one({
        "_id": ObjectId(user_id)
    })


def serialize_user(user: dict) -> dict:
    return {
        "id": str(user["_id"]),
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
        "is_active": user["is_active"],
    }

