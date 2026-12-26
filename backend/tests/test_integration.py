from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import hash_password
from app.db.mongodb import database
from app.main import app


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def _create_admin(email: str, password: str) -> str:
    now = datetime.now(timezone.utc)
    result = database["users"].insert_one(
        {
            "full_name": "Test Admin",
            "email": email,
            "hashed_password": hash_password(password),
            "role": "ADMIN",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    )
    return str(result.inserted_id)


def _register_and_login(client: TestClient, full_name: str, email: str, password: str):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "role": "ADMIN",  # Must be ignored by public registration
        },
    )
    assert reg.status_code == 201, reg.text
    user = reg.json()
    assert user["role"] == "STUDENT"
    assert "hashed_password" not in user
    assert "password_hash" not in user

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    return user, tokens, headers


def test_auth_refresh_and_security(client: TestClient):
    suffix = uuid4().hex[:8]
    password = "StrongPassword@123"
    email = f"auth_{suffix}@example.com"

    user, tokens, headers = _register_and_login(client, "Auth Student", email, password)

    # Duplicate email registration -> 409
    dup = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dup", "email": email, "password": password},
    )
    assert dup.status_code == 409

    # /me works
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == email

    # Refresh token issues a new access token
    refresh_ok = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_ok.status_code == 200
    new_access = refresh_ok.json()["access_token"]
    assert new_access != tokens["access_token"]
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {new_access}"},
        ).status_code
        == 200
    )

    # Access token used as refresh token -> 401
    bad_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["access_token"]},
    )
    assert bad_refresh.status_code == 401

    # Expired JWT -> 401
    expired_payload = {
        "sub": user["id"],
        "role": "STUDENT",
        "type": "access",
        "iat": datetime.now(timezone.utc) - timedelta(hours=2),
        "exp": datetime.now(timezone.utc) - timedelta(hours=1),
    }
    expired_token = jwt.encode(
        expired_payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        ).status_code
        == 401
    )

    # Invalid JWT -> 401
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        ).status_code
        == 401
    )

    # Missing auth -> 401 on student/protected endpoints (public scholarships allowed)
    assert client.get("/api/v1/students/profile").status_code == 401
    assert client.get("/api/v1/applications/my").status_code == 401
    assert client.get("/api/v1/saved-scholarships/").status_code == 401
    assert client.post("/api/v1/eligibility/check/507f1f77bcf86cd799439011").status_code == 401
    assert client.get("/api/v1/scholarships/search").status_code == 200

    # Student cannot access admin routes -> 403
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403

    # Malformed input -> 422
    assert (
        client.post(
            "/api/v1/auth/register",
            json={"full_name": "A", "email": "bad", "password": "123"},
        ).status_code
        == 422
    )


def test_full_end_to_end_workflow_and_isolation(client: TestClient):
    suffix = uuid4().hex[:8]
    password = "StrongPassword@123"

    admin_email = f"admin_{suffix}@example.com"
    _create_admin(admin_email, password)
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": admin_email, "password": password},
    )
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    student_a, tokens_a, headers_a = _register_and_login(
        client, "Student A", f"student_a_{suffix}@example.com", password
    )
    student_b, _, headers_b = _register_and_login(
        client, "Student B", f"student_b_{suffix}@example.com", password
    )

    # Institution CRUD + duplicate check
    inst_resp = client.post(
        "/api/v1/institutions/",
        headers=admin_headers,
        json={
            "name": f"RV College {suffix}",
            "state": "Karnataka",
            "district": "Bengaluru Urban",
            "institution_type": "Government Aided",
            "website": "https://example.edu",
        },
    )
    assert inst_resp.status_code == 201, inst_resp.text
    inst_id = inst_resp.json()["id"]

    assert (
        client.post(
            "/api/v1/institutions/",
            headers=admin_headers,
            json={"name": f"RV College {suffix}", "state": "Karnataka"},
        ).status_code
        == 409
    )
    assert client.get(f"/api/v1/institutions/{inst_id}").status_code == 200
    assert (
        client.put(
            f"/api/v1/institutions/{inst_id}",
            headers=admin_headers,
            json={"district": "Bengaluru"},
        ).status_code
        == 200
    )
    assert len(client.get("/api/v1/institutions/").json()) >= 1

    # Student A profile (linked to institution)
    prof_a = client.post(
        "/api/v1/students/profile",
        headers=headers_a,
        json={
            "date_of_birth": "2004-05-15",
            "gender": "Female",
            "state": "Karnataka",
            "district": "Bengaluru",
            "category": "OBC",
            "annual_family_income": 250000,
            "education_level": "Undergraduate",
            "course": "B.Tech",
            "institution_id": inst_id,
            "academic_percentage": 85.5,
            "current_year": 2,
        },
    )
    assert prof_a.status_code == 201, prof_a.text
    assert client.get("/api/v1/students/profile", headers=headers_a).status_code == 200
    assert (
        client.put(
            "/api/v1/students/profile",
            headers=headers_a,
            json={"academic_percentage": 88.0},
        ).status_code
        == 200
    )

    # Cannot delete institution referenced by Student A -> 409
    assert (
        client.delete(
            f"/api/v1/institutions/{inst_id}", headers=admin_headers
        ).status_code
        == 409
    )

    # Student B incomplete profile (missing income, percentage, year, institution)
    prof_b = client.post(
        "/api/v1/students/profile",
        headers=headers_b,
        json={
            "state": "Karnataka",
            "category": "OBC",
            "education_level": "Undergraduate",
        },
    )
    assert prof_b.status_code == 201, prof_b.text

    # Admin creates published scholarship with full eligibility_criteria
    future_deadline = (date.today() + timedelta(days=30)).isoformat()
    past_deadline = (date.today() - timedelta(days=5)).isoformat()

    sch_resp = client.post(
        "/api/v1/scholarships/",
        headers=admin_headers,
        json={
            "title": f"Karnataka STEM Grant {suffix}",
            "provider": "Karnataka Govt",
            "description": "STEM merit scholarship",
            "amount": 50000,
            "category": "OBC",
            "education_level": "Undergraduate",
            "state": "Karnataka",
            "application_deadline": future_deadline,
            "is_published": True,
            "eligibility_criteria": {
                "gender": "Female",
                "district": "Bengaluru",
                "course": "B.Tech",
                "academic_year": 2,
                "max_family_income": 300000,
                "min_percentage": 75.0,
                "institution_type": "Government Aided",
            },
        },
    )
    assert sch_resp.status_code == 201, sch_resp.text
    sch_id = sch_resp.json()["id"]
    assert sch_resp.json()["eligibility_criteria"]["institution_type"] == "Government Aided"

    # Admin creates unpublished + expired scholarship
    unpub_resp = client.post(
        "/api/v1/scholarships/",
        headers=admin_headers,
        json={
            "title": f"Draft Scholarship {suffix}",
            "provider": "Draft Org",
            "description": "Not published yet",
            "amount": 10000,
            "application_deadline": future_deadline,
            "is_published": False,
        },
    )
    assert unpub_resp.status_code == 201
    unpub_id = unpub_resp.json()["id"]

    expired_sch_resp = client.post(
        "/api/v1/scholarships/",
        headers=admin_headers,
        json={
            "title": f"Expired Grant {suffix}",
            "provider": "Old Org",
            "description": "Past deadline",
            "amount": 20000,
            "application_deadline": past_deadline,
            "is_published": True,
        },
    )
    assert expired_sch_resp.status_code == 201
    expired_sch_id = expired_sch_resp.json()["id"]

    # Update & delete scholarship (audit logs)
    assert (
        client.put(
            f"/api/v1/scholarships/{unpub_id}",
            headers=admin_headers,
            json={"amount": 12000},
        ).status_code
        == 200
    )
    admin_list = client.get("/api/v1/scholarships/admin/all", headers=admin_headers)
    assert admin_list.status_code == 200
    assert any(i["id"] == unpub_id for i in admin_list.json()["items"])

    # Anonymous & student cannot see unpublished scholarship
    assert client.get(f"/api/v1/scholarships/{unpub_id}").status_code == 404
    assert (
        client.get(f"/api/v1/scholarships/{unpub_id}", headers=headers_a).status_code
        == 404
    )
    # Anonymous CAN see published scholarship via list, search, and detail
    pub_list = client.get("/api/v1/scholarships/")
    assert pub_list.status_code == 200
    assert all(i["id"] != unpub_id for i in pub_list.json())
    assert any(i["id"] == sch_id for i in pub_list.json())
    pub_search = client.get(f"/api/v1/scholarships/search?q={suffix}")
    assert pub_search.status_code == 200
    assert all(i["id"] != unpub_id for i in pub_search.json()["items"])
    assert client.get(f"/api/v1/scholarships/{sch_id}").status_code == 200
    assert (
        client.delete(f"/api/v1/scholarships/{unpub_id}", headers=admin_headers).status_code
        == 200
    )

    # Search, filters, sorting, pagination & regex injection safety
    search = client.get(
        f"/api/v1/scholarships/search?q={suffix}&state=Karnataka&min_amount=10000&max_amount=60000&open_only=true&sort_by=amount&sort_order=desc&page=1&page_size=10",
        headers=headers_a,
    )
    assert search.status_code == 200
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["id"] == sch_id

    # Regex special chars must not match unrelated docs or raise 500
    regex_safe = client.get(
        "/api/v1/scholarships/search?q=.*",
        headers=headers_a,
    )
    assert regex_safe.status_code == 200
    assert regex_safe.json()["total"] == 0

    bracket_safe = client.get(
        "/api/v1/scholarships/search?q=[invalid",
        headers=headers_a,
    )
    assert bracket_safe.status_code == 200
    assert bracket_safe.json()["total"] == 0

    # Eligibility: MATCHED for Student A
    elig_a = client.post(f"/api/v1/eligibility/check/{sch_id}", headers=headers_a)
    assert elig_a.status_code == 200
    assert elig_a.json()["status"] == "MATCHED"
    assert elig_a.json()["eligible"] is True
    elig_a_results = client.get("/api/v1/eligibility/results", headers=headers_a).json()
    assert len(elig_a_results) == 1
    elig_a_id = elig_a_results[0]["id"]

    # Eligibility: INCOMPLETE for Student B
    elig_b = client.post(f"/api/v1/eligibility/check/{sch_id}", headers=headers_b)
    assert elig_b.status_code == 200
    assert elig_b.json()["status"] == "INCOMPLETE"
    assert elig_b.json()["eligible"] is None

    # Cross-student isolation for eligibility result
    assert (
        client.get(
            f"/api/v1/eligibility/results/{elig_a_id}", headers=headers_b
        ).status_code
        == 404
    )

    # Eligibility: UNMATCHED when student violates criterion
    high_pct_sch = client.post(
        "/api/v1/scholarships/",
        headers=admin_headers,
        json={
            "title": f"Topper Grant {suffix}",
            "provider": "Merit Trust",
            "description": "99% required",
            "amount": 100000,
            "application_deadline": future_deadline,
            "is_published": True,
            "eligibility_criteria": {"min_percentage": 99.0},
        },
    )
    high_pct_id = high_pct_sch.json()["id"]
    elig_unmatched = client.post(
        f"/api/v1/eligibility/check/{high_pct_id}", headers=headers_a
    )
    assert elig_unmatched.status_code == 200
    assert elig_unmatched.json()["status"] == "UNMATCHED"
    assert elig_unmatched.json()["eligible"] is False

    # Saved scholarships + duplicate prevention
    assert (
        client.post(
            f"/api/v1/saved-scholarships/{sch_id}", headers=headers_a
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/saved-scholarships/{sch_id}", headers=headers_a
        ).status_code
        == 409
    )
    assert (
        client.get(
            f"/api/v1/saved-scholarships/{sch_id}/status", headers=headers_a
        ).json()["is_saved"]
        is True
    )
    assert (
        client.delete(
            f"/api/v1/saved-scholarships/{sch_id}", headers=headers_a
        ).status_code
        == 200
    )

    # Applications: past deadline -> 400, ineligible -> 400
    assert (
        client.post(
            "/api/v1/applications/",
            headers=headers_a,
            json={"scholarship_id": expired_sch_id},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/applications/",
            headers=headers_a,
            json={"scholarship_id": high_pct_id},
        ).status_code
        == 400
    )

    # Valid application + duplicate prevention
    app_resp = client.post(
        "/api/v1/applications/",
        headers=headers_a,
        json={"scholarship_id": sch_id, "statement": "Requesting support."},
    )
    assert app_resp.status_code == 201, app_resp.text
    app_id = app_resp.json()["id"]

    assert (
        client.post(
            "/api/v1/applications/",
            headers=headers_a,
            json={"scholarship_id": sch_id},
        ).status_code
        == 409
    )

    # Cross-student isolation for applications
    assert (
        client.get(f"/api/v1/applications/{app_id}", headers=headers_b).status_code
        == 404
    )
    assert (
        client.put(
            f"/api/v1/applications/{app_id}/withdraw", headers=headers_b
        ).status_code
        == 404
    )

    # Admin updates status -> APPROVED
    status_resp = client.put(
        f"/api/v1/admin/applications/{app_id}/status",
        headers=admin_headers,
        json={"status": "APPROVED", "admin_remarks": "Verified documents"},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "APPROVED"

    # Cannot withdraw an already APPROVED application
    assert (
        client.put(
            f"/api/v1/applications/{app_id}/withdraw", headers=headers_a
        ).status_code
        == 400
    )

    # Student B applies and withdraws successfully
    app_b = client.post(
        "/api/v1/applications/",
        headers=headers_b,
        json={"scholarship_id": sch_id},
    )
    assert app_b.status_code == 201
    app_b_id = app_b.json()["id"]
    wd = client.put(f"/api/v1/applications/{app_b_id}/withdraw", headers=headers_b)
    assert wd.status_code == 200
    assert wd.json()["status"] == "WITHDRAWN"

    # Admin lists users & applications & stats
    users_resp = client.get("/api/v1/admin/users", headers=admin_headers)
    assert users_resp.status_code == 200
    for u in users_resp.json()["items"]:
        assert "hashed_password" not in u
    assert (
        client.get(
            f"/api/v1/admin/users/{student_a['id']}", headers=admin_headers
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/admin/applications/?status=APPROVED", headers=admin_headers
        ).json()["total"]
        == 1
    )
    stats = client.get("/api/v1/admin/stats", headers=admin_headers).json()
    assert stats["applications"]["total"] == 2
    assert stats["applications"]["by_status"]["APPROVED"] == 1
    assert stats["applications"]["by_status"]["WITHDRAWN"] == 1

    # Deactivate Student A -> blocks login, access token, and refresh token
    deact = client.put(
        f"/api/v1/admin/users/{student_a['id']}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": student_a["email"], "password": password},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/auth/me", headers=headers_a).status_code == 401
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens_a["refresh_token"]},
        ).status_code
        == 403
    )

    # Unlink institution from Student A, then delete institution succeeds
    database["students"].update_one(
        {"user_id": student_a["id"]}, {"$set": {"institution_id": None}}
    )
    assert (
        client.delete(
            f"/api/v1/institutions/{inst_id}", headers=admin_headers
        ).status_code
        == 200
    )

    # Verify all required audit log actions were recorded without sensitive fields
    audit_resp = client.get(
        "/api/v1/admin/audit-logs?page=1&page_size=100", headers=admin_headers
    )
    assert audit_resp.status_code == 200
    actions = {item["action"] for item in audit_resp.json()["items"]}
    expected_actions = {
        "USER_REGISTERED",
        "SCHOLARSHIP_CREATED",
        "SCHOLARSHIP_UPDATED",
        "SCHOLARSHIP_DELETED",
        "INSTITUTION_CREATED",
        "INSTITUTION_UPDATED",
        "INSTITUTION_DELETED",
        "USER_STATUS_UPDATED",
        "APPLICATION_STATUS_UPDATED",
    }
    assert expected_actions.issubset(actions), f"Missing actions: {expected_actions - actions}"
    for item in audit_resp.json()["items"]:
        meta = item.get("metadata") or {}
        assert "password" not in meta
        assert "hashed_password" not in meta
        assert "token" not in meta

    # Invalid ObjectIds -> 404
    for path in (
        "/api/v1/scholarships/bad-id",
        "/api/v1/institutions/bad-id",
        "/api/v1/applications/bad-id",
        "/api/v1/eligibility/results/bad-id",
    ):
        assert client.get(path, headers=headers_b).status_code == 404
