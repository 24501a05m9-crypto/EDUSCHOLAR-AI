from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db.mongodb import database
from app.main import app


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def _admin_headers(client: TestClient) -> dict:
    suffix = uuid4().hex[:8]
    email = f"src_admin_{suffix}@example.com"
    password = "StrongPassword@123"
    now = datetime.now(timezone.utc)
    database["users"].insert_one(
        {
            "full_name": "Source Admin",
            "email": email,
            "hashed_password": hash_password(password),
            "role": "ADMIN",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    )
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_source_registry_crud_validation_and_audit(client: TestClient):
    headers = _admin_headers(client)
    suffix = uuid4().hex[:8]

    # Invalid URL (non-http, embedded credentials) and invalid category -> 422
    assert (
        client.post(
            "/api/v1/admin/sources/",
            headers=headers,
            json={
                "name": f"Bad Scheme {suffix}",
                "official_url": "ftp://example.gov.in",
                "organization": "Org",
                "category": "CENTRAL_GOVERNMENT",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/admin/sources/",
            headers=headers,
            json={
                "name": f"Bad Creds {suffix}",
                "official_url": "https://user:secret@example.gov.in",
                "organization": "Org",
                "category": "CENTRAL_GOVERNMENT",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/admin/sources/",
            headers=headers,
            json={
                "name": f"Bad Cat {suffix}",
                "official_url": f"https://badcat-{suffix}.example.org",
                "organization": "Org",
                "category": "INVALID_CATEGORY",
            },
        ).status_code
        == 422
    )

    # Create valid central source
    created = client.post(
        "/api/v1/admin/sources/",
        headers=headers,
        json={
            "name": f"Central Portal {suffix}",
            "official_url": f"https://central-{suffix}.gov.in/",
            "organization": "Ministry Example",
            "category": "CENTRAL_GOVERNMENT",
            "description": "Central scholarship source",
            "collection_method": "MANUAL_IMPORT",
            "verification_status": "UNVERIFIED",
            "admin_notes": "Internal review pending",
        },
    )
    assert created.status_code == 201, created.text
    src = created.json()
    src_id = src["id"]
    assert src["status"] == "ACTIVE"
    assert src["verification_status"] == "UNVERIFIED"
    assert src["last_checked_at"] is None

    # Duplicate name (case-insensitive) -> 409
    assert (
        client.post(
            "/api/v1/admin/sources/",
            headers=headers,
            json={
                "name": f"central portal {suffix}",
                "official_url": f"https://other-{suffix}.gov.in",
                "organization": "Other",
                "category": "OTHER",
            },
        ).status_code
        == 409
    )

    # Duplicate normalized URL (without trailing slash) -> 409
    assert (
        client.post(
            "/api/v1/admin/sources/",
            headers=headers,
            json={
                "name": f"Another Name {suffix}",
                "official_url": f"https://central-{suffix}.gov.in",
                "organization": "Other",
                "category": "OTHER",
            },
        ).status_code
        == 409
    )

    # Create second state source for filter/pagination tests
    state_src = client.post(
        "/api/v1/admin/sources/",
        headers=headers,
        json={
            "name": f"Karnataka Portal {suffix}",
            "official_url": f"https://ka-{suffix}.gov.in",
            "organization": "Karnataka Dept",
            "category": "STATE_GOVERNMENT",
            "state": "Karnataka",
            "collection_method": "RSS",
            "verification_status": "UNDER_REVIEW",
        },
    )
    assert state_src.status_code == 201
    state_src_id = state_src.json()["id"]

    # List, filter, regex safety, and pagination
    by_state = client.get(
        f"/api/v1/admin/sources/?category=STATE_GOVERNMENT&state=Karnataka&verification_status=UNDER_REVIEW&q={suffix}",
        headers=headers,
    )
    assert by_state.status_code == 200
    assert by_state.json()["total"] == 1
    assert by_state.json()["items"][0]["id"] == state_src_id

    # Regex special chars return 0 instead of 500
    assert (
        client.get("/api/v1/admin/sources/?q=.*", headers=headers).json()["total"] == 0
    )

    pg1 = client.get(
        f"/api/v1/admin/sources/?q={suffix}&page=1&page_size=1", headers=headers
    ).json()
    assert pg1["total"] == 2 and pg1["total_pages"] == 2 and len(pg1["items"]) == 1

    # Retrieve single & invalid ID
    assert client.get(f"/api/v1/admin/sources/{src_id}", headers=headers).status_code == 200
    assert client.get("/api/v1/admin/sources/bad-id", headers=headers).status_code == 404

    # Empty update -> 400, valid update -> 200
    assert client.put(f"/api/v1/admin/sources/{src_id}", headers=headers, json={}).status_code == 400
    upd = client.put(
        f"/api/v1/admin/sources/{src_id}",
        headers=headers,
        json={"verification_status": "VERIFIED", "admin_notes": "Checked manually"},
    )
    assert upd.status_code == 200
    assert upd.json()["verification_status"] == "VERIFIED"

    # Status toggle ACTIVE -> INACTIVE -> DISABLED -> ACTIVE
    st = client.put(
        f"/api/v1/admin/sources/{src_id}/status",
        headers=headers,
        json={"status": "INACTIVE"},
    )
    assert st.status_code == 200 and st.json()["status"] == "INACTIVE"
    assert (
        client.get(
            f"/api/v1/admin/sources/?status=INACTIVE&q={suffix}", headers=headers
        ).json()["total"]
        == 1
    )

    # Safe delete guard when referenced by a scholarship
    now = datetime.now(timezone.utc)
    sch_id = database["scholarships"].insert_one(
        {
            "title": f"Linked Grant {suffix}",
            "provider": "Test",
            "description": "Linked to source",
            "amount": 1000,
            "application_deadline": now,
            "source_id": src_id,
            "is_published": False,
            "is_archived": False,
            "created_at": now,
            "updated_at": now,
        }
    ).inserted_id
    assert (
        client.delete(f"/api/v1/admin/sources/{src_id}", headers=headers).status_code
        == 409
    )
    database["scholarships"].delete_one({"_id": sch_id})

    # Delete succeeds once unreferenced
    assert (
        client.delete(f"/api/v1/admin/sources/{src_id}", headers=headers).status_code
        == 200
    )
    assert (
        client.delete(f"/api/v1/admin/sources/{state_src_id}", headers=headers).status_code
        == 200
    )

    # Verify audit logs recorded
    logs = client.get("/api/v1/admin/audit-logs?entity_type=SCHOLARSHIP_SOURCE&page_size=50", headers=headers)
    actions = {item["action"] for item in logs.json()["items"]}
    assert {
        "SOURCE_CREATED",
        "SOURCE_UPDATED",
        "SOURCE_STATUS_UPDATED",
        "SOURCE_DELETED",
    }.issubset(actions)
