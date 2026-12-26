from datetime import datetime, time, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db.mongodb import database
from app.main import app
from app.repositories.notification_repository import (
    acquire_scheduler_lock,
    email_deliveries_collection,
    release_scheduler_lock,
)
from app.schemas.notification import NotificationCategory
from app.services.email_service import set_email_sender
from app.services.notification_service import (
    notify_students_for_published_scholarship,
    process_pending_emails,
    send_deadline_reminders,
    send_notification,
)


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def reset_mock_sender():
    yield
    set_email_sender(None)


def _register_student(client: TestClient, name: str):
    suffix = uuid4().hex[:8]
    email = f"notif_{suffix}@example.com"
    pwd = "StrongPassword@123"
    r = client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": pwd},
    )
    assert r.status_code == 201
    user = r.json()
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": pwd}).json()[
        "access_token"
    ]
    return user, {"Authorization": f"Bearer {tok}"}


def _create_admin(client: TestClient):
    suffix = uuid4().hex[:8]
    email = f"notif_adm_{suffix}@example.com"
    pwd = "StrongPassword@123"
    now = datetime.now(timezone.utc)
    database["users"].insert_one(
        {
            "full_name": "Notif Admin",
            "email": email,
            "hashed_password": hash_password(pwd),
            "role": "ADMIN",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    )
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": pwd}).json()[
        "access_token"
    ]
    return {"Authorization": f"Bearer {tok}"}


def test_preferences_defaults_notifications_read_and_isolation(client: TestClient):
    user_a, hdr_a = _register_student(client, "Student A")
    _, hdr_b = _register_student(client, "Student B")

    # Default preferences enable email globally and per category
    prefs = client.get("/api/v1/notifications/preferences", headers=hdr_a).json()
    assert prefs["email_enabled"] is True
    assert prefs["in_app_enabled"] is True
    assert prefs["categories"]["SCHOLARSHIP_DEADLINE"] is True

    # Registration created welcome notification
    lst = client.get("/api/v1/notifications/", headers=hdr_a).json()
    assert lst["total"] >= 1
    assert lst["unread_count"] >= 1
    first_id = lst["items"][0]["id"]

    # Student B cannot mark Student A's notification read -> 404
    assert (
        client.put(f"/api/v1/notifications/{first_id}/read", headers=hdr_b).status_code
        == 404
    )

    # Student A marks individual read & then mark all read
    marked = client.put(f"/api/v1/notifications/{first_id}/read", headers=hdr_a)
    assert marked.status_code == 200 and marked.json()["is_read"] is True
    assert (
        client.get("/api/v1/notifications/unread-count", headers=hdr_a).json()[
            "unread_count"
        ]
        == lst["unread_count"] - 1
    )
    assert client.put("/api/v1/notifications/read-all", headers=hdr_a).status_code == 200
    assert (
        client.get("/api/v1/notifications/unread-count", headers=hdr_a).json()[
            "unread_count"
        ]
        == 0
    )

    # Update preferences: disable SCHOLARSHIP_DEADLINE emails
    upd = client.put(
        "/api/v1/notifications/preferences",
        headers=hdr_a,
        json={
            "email_enabled": True,
            "categories": {
                "NEW_MATCHING_SCHOLARSHIP": True,
                "SCHOLARSHIP_DEADLINE": False,
                "APPLICATION_STATUS": True,
                "NEW_SCHOLARSHIP_ANNOUNCEMENT": True,
                "ACCOUNT_UPDATE": True,
            },
        },
    )
    assert upd.status_code == 200
    assert upd.json()["categories"]["SCHOLARSHIP_DEADLINE"] is False

    # Send deadline notification -> in-app created, email marked SKIPPED
    res = send_notification(
        user_id=user_a["id"],
        category=NotificationCategory.SCHOLARSHIP_DEADLINE,
        title="Test Skip",
        message="Email should be skipped",
        idempotency_key=f"skip_test:{user_a['id']}",
    )
    assert res is not None and res["email_status"] == "SKIPPED"

    # Duplicate idempotency key is prevented
    dup = send_notification(
        user_id=user_a["id"],
        category=NotificationCategory.SCHOLARSHIP_DEADLINE,
        title="Test Skip Dup",
        message="Should not insert",
        idempotency_key=f"skip_test:{user_a['id']}",
    )
    assert dup is None


def test_matching_and_ineligible_scholarship_notifications(client: TestClient):
    user_match, hdr_match = _register_student(client, "Match Student")
    user_incomp, hdr_incomp = _register_student(client, "Incomplete Student")
    user_fail, hdr_fail = _register_student(client, "Fail Student")

    client.post(
        "/api/v1/students/profile",
        headers=hdr_match,
        json={"state": "Karnataka", "category": "OBC", "education_level": "Undergraduate", "academic_percentage": 85},
    )
    client.post(
        "/api/v1/students/profile",
        headers=hdr_incomp,
        json={"state": "Karnataka", "category": "OBC", "education_level": "Undergraduate"},
    )
    client.post(
        "/api/v1/students/profile",
        headers=hdr_fail,
        json={"state": "Maharashtra", "category": "General", "education_level": "Postgraduate", "academic_percentage": 60},
    )

    now = datetime.now(timezone.utc)
    sch = {
        "title": f"KA Match {uuid4().hex[:6]}",
        "provider": "KA Govt",
        "description": "Grant",
        "amount": 50000,
        "state": "Karnataka",
        "category": "OBC",
        "education_level": "Undergraduate",
        "eligibility_criteria": {"min_percentage": 75},
        "application_deadline": now + timedelta(days=20),
        "is_published": True,
        "is_archived": False,
        "created_at": now,
        "updated_at": now,
    }
    res = database["scholarships"].insert_one(sch)
    sch["_id"] = res.inserted_id

    counts = notify_students_for_published_scholarship(sch)
    assert counts["matched"] >= 1
    assert counts["announcements"] >= 1
    assert counts["skipped_ineligible"] >= 1

    match_cats = {
        item["category"]
        for item in client.get("/api/v1/notifications/", headers=hdr_match).json()["items"]
    }
    assert "NEW_MATCHING_SCHOLARSHIP" in match_cats

    incomp_cats = {
        item["category"]
        for item in client.get("/api/v1/notifications/", headers=hdr_incomp).json()["items"]
    }
    assert "NEW_SCHOLARSHIP_ANNOUNCEMENT" in incomp_cats

    fail_cats = {
        item["category"]
        for item in client.get("/api/v1/notifications/", headers=hdr_fail).json()["items"]
    }
    assert "NEW_MATCHING_SCHOLARSHIP" not in fail_cats
    assert "NEW_SCHOLARSHIP_ANNOUNCEMENT" not in fail_cats

    # Running again is idempotent (0 new duplicates)
    counts2 = notify_students_for_published_scholarship(sch)
    assert counts2["matched"] == 0 and counts2["announcements"] == 0


def test_deadline_reminders_and_withdrawn_exclusion(client: TestClient):
    _, hdr_saved = _register_student(client, "Saved Student")
    _, hdr_withdrawn = _register_student(client, "Withdrawn Student")

    client.post("/api/v1/students/profile", headers=hdr_saved, json={"state": "Karnataka"})
    client.post("/api/v1/students/profile", headers=hdr_withdrawn, json={"state": "Karnataka"})

    tz = ZoneInfo("Asia/Kolkata")
    now_ist = datetime.now(tz)
    d3 = now_ist.date() + timedelta(days=3)
    sch_id = str(
        database["scholarships"]
        .insert_one(
            {
                "title": f"3-Day Grant {uuid4().hex[:6]}",
                "provider": "Test Govt",
                "description": "Reminder test",
                "amount": 25000,
                "state": "Karnataka",
                "application_deadline": datetime.combine(d3, time.min, tzinfo=timezone.utc),
                "is_published": True,
                "is_archived": False,
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
            }
        )
        .inserted_id
    )

    assert client.post(f"/api/v1/saved-scholarships/{sch_id}", headers=hdr_saved).status_code == 201
    app_w = client.post(f"/api/v1/applications/", headers=hdr_withdrawn, json={"scholarship_id": sch_id})
    assert app_w.status_code == 201
    assert client.put(f"/api/v1/applications/{app_w.json()['id']}/withdraw", headers=hdr_withdrawn).status_code == 200

    first = send_deadline_reminders(reference_now=now_ist)
    assert first["sent"] == 1
    # Re-run -> 0 duplicates
    second = send_deadline_reminders(reference_now=now_ist)
    assert second["sent"] == 0

    saved_cats = [
        i["category"] for i in client.get("/api/v1/notifications/", headers=hdr_saved).json()["items"]
    ]
    assert "SCHOLARSHIP_DEADLINE" in saved_cats
    withdrawn_cats = [
        i["category"] for i in client.get("/api/v1/notifications/", headers=hdr_withdrawn).json()["items"]
    ]
    assert "SCHOLARSHIP_DEADLINE" not in withdrawn_cats


def test_email_delivery_success_retry_failure_and_scheduler_lock(client: TestClient):
    user, _ = _register_student(client, "Email Test User")
    adm_hdr = _create_admin(client)

    sent_messages = []

    def mock_ok(**kwargs):
        sent_messages.append(kwargs)

    # Clear any prior pending deliveries from registration so assertions are isolated
    email_deliveries_collection.delete_many({})

    set_email_sender(mock_ok)
    send_notification(
        user_id=user["id"],
        category=NotificationCategory.APPLICATION_STATUS,
        title="Approved!",
        message="Congrats",
        idempotency_key=f"email_ok:{uuid4().hex[:6]}",
    )
    stats_ok = process_pending_emails(limit=10)
    assert stats_ok["sent"] == 1 and len(sent_messages) == 1
    assert "EduScholar AI" in sent_messages[0]["html_body"]
    assert "Notification Preferences" in sent_messages[0]["html_body"]

    # Failing provider -> RETRYING then FAILED after max_attempts
    def mock_fail(**kwargs):
        raise RuntimeError("SMTP temporarily down")

    set_email_sender(mock_fail)
    send_notification(
        user_id=user["id"],
        category=NotificationCategory.ACCOUNT_UPDATE,
        title="Fail Test",
        message="Should retry",
        idempotency_key=f"email_fail:{uuid4().hex[:6]}",
    )
    r1 = process_pending_emails(limit=10)
    assert r1["retrying"] == 1

    # Force retry window due for attempts 2 and 3
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    email_deliveries_collection.update_many(
        {"status": "RETRYING"}, {"$set": {"next_retry_at": past}}
    )
    r2 = process_pending_emails(limit=10)
    assert r2["retrying"] == 1

    email_deliveries_collection.update_many(
        {"status": "RETRYING"}, {"$set": {"next_retry_at": past}}
    )
    r3 = process_pending_emails(limit=10)
    assert r3["failed"] == 1

    # Admin can inspect failed deliveries
    deliv = client.get("/api/v1/notifications/admin/deliveries?status=FAILED", headers=adm_hdr)
    assert deliv.status_code == 200 and deliv.json()["total"] == 1

    # Distributed scheduler lock prevents concurrent duplicate execution
    lock_name = f"test_lock_{uuid4().hex[:6]}"
    assert acquire_scheduler_lock(lock_name, "worker-A", lease_seconds=60) is True
    assert acquire_scheduler_lock(lock_name, "worker-B", lease_seconds=60) is False
    release_scheduler_lock(lock_name, "worker-A")
    assert acquire_scheduler_lock(lock_name, "worker-B", lease_seconds=60) is True
