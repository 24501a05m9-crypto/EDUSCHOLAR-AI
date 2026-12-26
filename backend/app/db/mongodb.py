
from pymongo import MongoClient
from app.core.config import settings

client = MongoClient(
    settings.DATABASE_URL,
    serverSelectionTimeoutMS=10000,
)

database = client[settings.MONGODB_DB_NAME]


def check_mongodb_connection():
    client.admin.command("ping")
    return True


def close_mongodb_connection():
    client.close()
