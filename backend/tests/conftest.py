import os

# Force tests to use an isolated database so eduscholar_db is never touched.
os.environ["MONGODB_DB_NAME"] = "eduscholar_test_db"
os.environ["NOTIFICATION_SCHEDULER_ENABLED"] = "false"
os.environ["SMTP_ENABLED"] = "false"
os.environ["RATE_LIMIT_LOGIN_MAX"] = "200"
os.environ["RATE_LIMIT_REGISTER_MAX"] = "200"
os.environ["RATE_LIMIT_AI_CHAT_MAX"] = "200"

import pytest
from app.db.mongodb import database


TEST_COLLECTIONS = [
    "users",
    "students",
    "institutions",
    "scholarships",
    "scholarship_sources",
    "eligibility_results",
    "saved_scholarships",
    "applications",
    "audit_logs",
    "notifications",
    "notification_preferences",
    "email_deliveries",
    "scheduler_locks",
    "ai_knowledge_documents",
    "ai_recommendations",
    "collection_runs",
    "scholarship_review_queue",
    "rate_limits",
]


def _clear_test_db():
    assert database.name == "eduscholar_test_db", "Refusing to clear non-test database!"
    for name in TEST_COLLECTIONS:
        database[name].delete_many({})


@pytest.fixture(scope="session", autouse=True)
def isolated_test_database():
    _clear_test_db()
    yield
    _clear_test_db()
