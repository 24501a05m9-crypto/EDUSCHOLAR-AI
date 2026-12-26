from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def _sample_path(path: str) -> str:
    return (
        path.replace("{institution_id}", "507f1f77bcf86cd799439011")
        .replace("{scholarship_id}", "507f1f77bcf86cd799439011")
        .replace("{source_id}", "507f1f77bcf86cd799439011")
        .replace("{notification_id}", "507f1f77bcf86cd799439011")
        .replace("{doc_id}", "507f1f77bcf86cd799439011")
        .replace("{run_id}", "507f1f77bcf86cd799439011")
        .replace("{review_id}", "507f1f77bcf86cd799439011")
        .replace("{application_id}", "507f1f77bcf86cd799439011")
        .replace("{result_id}", "507f1f77bcf86cd799439011")
        .replace("{user_id}", "507f1f77bcf86cd799439011")
    )


def test_openapi_has_70_operations_and_security_on_protected_routes():
    schema = app.openapi()
    paths = schema["paths"]

    operations = [
        (method.upper(), path, op)
        for path, methods in paths.items()
        for method, op in methods.items()
    ]
    assert len(operations) == 70

    public_ops = {
        ("GET", "/"),
        ("GET", "/api/v1/health"),
        ("POST", "/api/v1/auth/register"),
        ("POST", "/api/v1/auth/login"),
        ("POST", "/api/v1/auth/refresh"),
        ("GET", "/api/v1/institutions/"),
        ("GET", "/api/v1/institutions/{institution_id}"),
        ("GET", "/api/v1/scholarships/"),
        ("GET", "/api/v1/scholarships/search"),
        ("GET", "/api/v1/scholarships/{scholarship_id}"),
    }

    for method, path, op in operations:
        if (method, path) in public_ops:
            assert not op.get("security"), f"{method} {path} should be public"
        else:
            assert op.get("security"), f"{method} {path} must declare auth security"


def test_all_60_protected_endpoints_return_401_without_token(client: TestClient):
    paths = app.openapi()["paths"]
    checked = 0
    for path, methods in paths.items():
        for method, op in methods.items():
            if not op.get("security"):
                continue
            resp = client.request(method.upper(), _sample_path(path))
            assert resp.status_code == 401, (
                f"{method.upper()} {path} returned {resp.status_code} instead of 401"
            )
            checked += 1
    assert checked == 60


def test_all_36_admin_endpoints_return_403_for_student(client: TestClient):
    suffix = uuid4().hex[:8]
    email = f"contract_student_{suffix}@example.com"
    password = "StrongPassword@123"

    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Contract Student", "email": email, "password": password},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    admin_ops = [
        ("GET", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/users/507f1f77bcf86cd799439011"),
        ("PUT", "/api/v1/admin/users/507f1f77bcf86cd799439011/status"),
        ("GET", "/api/v1/admin/applications/"),
        ("PUT", "/api/v1/admin/applications/507f1f77bcf86cd799439011/status"),
        ("GET", "/api/v1/admin/stats"),
        ("GET", "/api/v1/admin/audit-logs"),
        ("GET", "/api/v1/notifications/admin/deliveries"),
        ("POST", "/api/v1/admin/sources/"),
        ("GET", "/api/v1/admin/sources/"),
        ("GET", "/api/v1/admin/sources/507f1f77bcf86cd799439011"),
        ("PUT", "/api/v1/admin/sources/507f1f77bcf86cd799439011"),
        ("PUT", "/api/v1/admin/sources/507f1f77bcf86cd799439011/status"),
        ("DELETE", "/api/v1/admin/sources/507f1f77bcf86cd799439011"),
        ("POST", "/api/v1/institutions/"),
        ("PUT", "/api/v1/institutions/507f1f77bcf86cd799439011"),
        ("DELETE", "/api/v1/institutions/507f1f77bcf86cd799439011"),
        ("POST", "/api/v1/scholarships/"),
        ("GET", "/api/v1/scholarships/admin/all"),
        ("PUT", "/api/v1/scholarships/507f1f77bcf86cd799439011"),
        ("DELETE", "/api/v1/scholarships/507f1f77bcf86cd799439011"),
        ("POST", "/api/v1/admin/ai/knowledge/ingest"),
        ("GET", "/api/v1/admin/ai/knowledge/"),
        ("GET", "/api/v1/admin/ai/knowledge/507f1f77bcf86cd799439011"),
        ("DELETE", "/api/v1/admin/ai/knowledge/507f1f77bcf86cd799439011"),
        ("GET", "/api/v1/admin/collection/status"),
        ("POST", "/api/v1/admin/collection/sources/507f1f77bcf86cd799439011/run"),
        ("POST", "/api/v1/admin/collection/run-all"),
        ("POST", "/api/v1/admin/collection/sources/507f1f77bcf86cd799439011/import-csv"),
        ("POST", "/api/v1/admin/collection/expire"),
        ("GET", "/api/v1/admin/collection/runs"),
        ("GET", "/api/v1/admin/collection/runs/507f1f77bcf86cd799439011"),
        ("GET", "/api/v1/admin/collection/review"),
        ("GET", "/api/v1/admin/collection/review/507f1f77bcf86cd799439011"),
        ("POST", "/api/v1/admin/collection/review/507f1f77bcf86cd799439011/approve"),
        ("POST", "/api/v1/admin/collection/review/507f1f77bcf86cd799439011/reject"),
    ]
    for method, path in admin_ops:
        kwargs = {"headers": headers}
        if method in ("POST", "PUT"):
            if path.endswith("/status") and "sources" in path:
                kwargs["json"] = {"status": "INACTIVE"}
            elif path.endswith("/status") and "users" in path:
                kwargs["json"] = {"is_active": False}
            elif path.endswith("/status") and "applications" in path:
                kwargs["json"] = {"status": "APPROVED"}
            elif "admin/sources" in path:
                kwargs["json"] = {
                    "name": "Blocked Source",
                    "official_url": "https://blocked.example.org",
                    "organization": "Blocked Org",
                    "category": "OTHER",
                }
            elif "institutions" in path:
                kwargs["json"] = {"name": "Blocked Inst", "state": "Karnataka"}
            elif "admin/ai/knowledge" in path:
                kwargs["json"] = {
                    "doc_type": "FAQ",
                    "title": "Blocked FAQ",
                    "content": "This content should never be ingested by a student.",
                    "source_id": "507f1f77bcf86cd799439011",
                }
            elif "admin/collection" in path and path.endswith("/approve"):
                kwargs["json"] = {"publish": True}
            elif "admin/collection" in path and path.endswith("/reject"):
                kwargs["json"] = {"review_notes": "Blocked student"}
            else:
                kwargs["json"] = {
                    "title": "Blocked Scholarship",
                    "provider": "Blocked",
                    "description": "Should be forbidden",
                    "amount": 1000,
                    "application_deadline": (date.today() + timedelta(days=10)).isoformat(),
                }
        resp = client.request(method, path, **kwargs)
        assert resp.status_code == 403, (
            f"Student got {resp.status_code} on admin endpoint {method} {path}"
        )


def test_validation_and_error_contracts(client: TestClient):
    suffix = uuid4().hex[:8]
    email = f"val_student_{suffix}@example.com"
    password = "StrongPassword@123"

    # Missing required field -> 422
    assert client.post("/api/v1/auth/register", json={"email": email}).status_code == 422
    assert client.post("/api/v1/auth/login", json={"email": email}).status_code == 422
    assert client.post("/api/v1/auth/refresh", json={}).status_code == 422

    # Register and login student
    assert (
        client.post(
            "/api/v1/auth/register",
            json={"full_name": "Val Student", "email": email, "password": password},
        ).status_code
        == 201
    )
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Student profile validation -> 422
    assert (
        client.post(
            "/api/v1/students/profile",
            headers=headers,
            json={"state": "Karnataka", "academic_percentage": 150},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/students/profile",
            headers=headers,
            json={"state": "Karnataka", "annual_family_income": -50},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/students/profile",
            headers=headers,
            json={"state": "Karnataka", "current_year": 99},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/students/profile",
            headers=headers,
            json={"state": "Karnataka"},
        ).status_code
        == 201
    )
    # Empty update body -> 400
    assert (
        client.put("/api/v1/students/profile", headers=headers, json={}).status_code
        == 400
    )

    # Search query parameter validation -> 422 / 400
    assert (
        client.get("/api/v1/scholarships/search?page=0", headers=headers).status_code
        == 422
    )
    assert (
        client.get("/api/v1/scholarships/search?page_size=500", headers=headers).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/scholarships/search?sort_by=invalid_field", headers=headers
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/scholarships/search?min_amount=50000&max_amount=10000",
            headers=headers,
        ).status_code
        == 400
    )

    # Public invalid institution ID -> 404
    assert client.get("/api/v1/institutions/not-an-objectid").status_code == 404
