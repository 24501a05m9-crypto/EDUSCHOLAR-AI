from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.main import app
from app.repositories.ai_repository import ai_knowledge_collection
from app.repositories.user_repository import users_collection


def _create_user_and_token(client: TestClient, role: str, prefix: str) -> tuple[str, dict]:
    suffix = uuid4().hex[:8]
    email = f"{prefix}_{suffix}@example.com"
    password = "StrongPassword@123"
    now = datetime.now(timezone.utc)
    res = users_collection.insert_one(
        {
            "full_name": f"{prefix} User",
            "email": email,
            "hashed_password": hash_password(password),
            "role": role,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    )
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return str(res.inserted_id), {"Authorization": f"Bearer {login.json()['access_token']}"}


def _create_source(client: TestClient, admin_headers: dict, **overrides) -> dict:
    suffix = uuid4().hex[:6]
    payload = {
        "name": f"Master Test Source {suffix}",
        "official_url": f"https://portal-{suffix}.example.gov.in/info",
        "organization": "Test Ministry",
        "category": "CENTRAL_GOVERNMENT",
        "state": "Karnataka",
        "collection_method": "MANUAL_IMPORT",
        "status": "ACTIVE",
        "verification_status": "VERIFIED",
        "auto_collect_enabled": False,
    }
    payload.update(overrides)
    resp = client.post("/api/v1/admin/sources/", headers=admin_headers, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_application_url_validation_auto_verify_timestamp_and_rag_sync():
    client = TestClient(app)
    _, admin_headers = _create_user_and_token(client, "ADMIN", "mf_admin")
    src = _create_source(client, admin_headers)
    suffix = uuid4().hex[:6]
    info_url = f"https://info-{suffix}.example.gov.in/scheme"
    apply_url = f"https://apply-{suffix}.example.gov.in/form"

    # Reject unsafe URLs
    bad = client.post(
        "/api/v1/scholarships/",
        headers=admin_headers,
        json={
            "title": f"Bad URL Scheme {suffix}",
            "provider": "Test Ministry",
            "amount": 10000,
            "application_url": "javascript:alert(1)",
        },
    )
    assert bad.status_code == 422

    bad_creds = client.post(
        "/api/v1/scholarships/",
        headers=admin_headers,
        json={
            "title": f"Creds URL Scheme {suffix}",
            "provider": "Test Ministry",
            "amount": 10000,
            "official_url": "https://user:pass@example.gov.in/scheme",
        },
    )
    assert bad_creds.status_code == 422

    # Create pending manual entry with separate info & application URLs
    created_resp = client.post(
        "/api/v1/scholarships/",
        headers=admin_headers,
        json={
            "title": f"Verified Portal Scholarship {suffix}",
            "provider": "Test Ministry",
            "description": "Supports undergraduate engineering students.",
            "amount": 50000,
            "category": "GENERAL",
            "education_level": "Undergraduate",
            "state": "Karnataka",
            "source_id": src["id"],
            "official_url": info_url,
            "application_url": apply_url,
            "required_documents": ["Aadhaar", "Marksheet"],
            "application_instructions": "Submit directly on the official portal.",
            "application_deadline": (date.today() + timedelta(days=30)).isoformat(),
            "is_published": False,
            "verification_status": "UNVERIFIED",
        },
    )
    assert created_resp.status_code == 201, created_resp.text
    created = created_resp.json()
    assert created["official_url"] == info_url
    assert created["application_url"] == apply_url
    assert created["is_published"] is False
    assert created["verification_status"] == "UNVERIFIED"
    assert created["last_verified_at"] is None

    # Verify & publish without explicit last_verified_at -> auto-stamps timestamp and syncs RAG
    pub_resp = client.put(
        f"/api/v1/scholarships/{created['id']}",
        headers=admin_headers,
        json={"is_published": True, "verification_status": "VERIFIED"},
    )
    assert pub_resp.status_code == 200, pub_resp.text
    published = pub_resp.json()
    assert published["is_published"] is True
    assert published["verification_status"] == "VERIFIED"
    assert published["last_verified_at"] is not None
    assert published["application_url"] == apply_url

    docs = list(
        ai_knowledge_collection.find(
            {"scholarship_id": created["id"], "is_active": True}
        )
    )
    combined = "\n".join(d["content"] for d in docs)
    assert f"Official Information URL: {info_url}" in combined
    assert f"Application Portal URL: {apply_url}" in combined

    # Student recommendations include application_url
    _, stu_headers = _create_user_and_token(client, "STUDENT", "mf_stu")
    prof_resp = client.post(
        "/api/v1/students/profile",
        headers=stu_headers,
        json={
            "state": "Karnataka",
            "category": "GENERAL",
            "education_level": "Undergraduate",
            "annual_family_income": 200000,
            "percentage": 80,
        },
    )
    assert prof_resp.status_code == 201, prof_resp.text
    rec_resp = client.post("/api/v1/ai/recommendations/refresh", headers=stu_headers)
    assert rec_resp.status_code == 200, rec_resp.text
    items = rec_resp.json()["items"]
    match = next((i for i in items if i["scholarship_id"] == created["id"]), None)
    assert match is not None
    assert match["official_url"] == info_url
    assert match["application_url"] == apply_url


def test_source_url_filters_and_regex_escape_safety():
    client = TestClient(app)
    _, admin_headers = _create_user_and_token(client, "ADMIN", "mf_flt_admin")
    suffix = uuid4().hex[:6]
    src = _create_source(
        client,
        admin_headers,
        official_url=f"https://unique-src-{suffix}.example.gov.in/catalog",
    )
    info_url = f"https://unique-info-{suffix}.example.gov.in/details"
    apply_url = f"https://unique-apply-{suffix}.example.gov.in/portal"

    s_resp = client.post(
        "/api/v1/scholarships/",
        headers=admin_headers,
        json={
            "title": f"Filterable Scheme {suffix}",
            "provider": "Filter Dept",
            "description": "Filterable scholarship test description.",
            "amount": 25000,
            "category": "OBC",
            "state": "Maharashtra",
            "official_url": info_url,
            "application_url": apply_url,
            "application_deadline": (date.today() + timedelta(days=20)).isoformat(),
            "is_published": True,
        },
    )
    assert s_resp.status_code == 201, s_resp.text
    sid = s_resp.json()["id"]

    # Public search combined with q + open_only + source_url (verifies $and safety)
    by_info = client.get(
        "/api/v1/scholarships/search",
        params={"q": suffix, "open_only": "true", "source_url": f"unique-info-{suffix}"},
    )
    assert by_info.status_code == 200, by_info.text
    assert [i["id"] for i in by_info.json()["items"]] == [sid]

    by_apply = client.get(
        "/api/v1/scholarships/search",
        params={"source_url": f"unique-apply-{suffix}"},
    )
    assert by_apply.status_code == 200, by_apply.text
    assert [i["id"] for i in by_apply.json()["items"]] == [sid]

    # Regex metacharacters must be escaped literally, not match all
    regex_probe = client.get(
        "/api/v1/scholarships/search",
        params={"source_url": ".*"},
    )
    assert regex_probe.status_code == 200
    assert regex_probe.json()["total"] == 0

    # Admin scholarships source_url filter
    admin_s = client.get(
        "/api/v1/scholarships/admin/all",
        headers=admin_headers,
        params={"source_url": f"unique-apply-{suffix}"},
    )
    assert admin_s.status_code == 200, admin_s.text
    assert [i["id"] for i in admin_s.json()["items"]] == [sid]

    # Admin sources source_url filter & regex escape
    src_match = client.get(
        "/api/v1/admin/sources/",
        headers=admin_headers,
        params={"source_url": f"unique-src-{suffix}"},
    )
    assert src_match.status_code == 200, src_match.text
    assert [i["id"] for i in src_match.json()["items"]] == [src["id"]]

    src_regex = client.get(
        "/api/v1/admin/sources/",
        headers=admin_headers,
        params={"source_url": ".*"},
    )
    assert src_regex.status_code == 200
    assert src_regex.json()["total"] == 0


def test_csv_import_and_review_approve_preserve_application_url():
    client = TestClient(app)
    _, admin_headers = _create_user_and_token(client, "ADMIN", "mf_csv_admin")
    src = _create_source(client, admin_headers)
    suffix = uuid4().hex[:6]
    info_url = f"https://csv-info-{suffix}.example.gov.in/guide"
    apply_url = f"https://csv-apply-{suffix}.example.gov.in/submit"
    deadline = (date.today() + timedelta(days=45)).isoformat()

    csv_content = (
        "title,provider,description,amount,category,state,official_url,application_url,application_deadline\n"
        f"CSV Scheme {suffix},CSV Dept,Official imported entry,15000,GENERAL,Karnataka,{info_url},{apply_url},{deadline}\n"
    )
    imp = client.post(
        f"/api/v1/admin/collection/sources/{src['id']}/import-csv",
        headers={**admin_headers, "Content-Type": "text/csv"},
        content=csv_content.encode("utf-8"),
    )
    assert imp.status_code == 201, imp.text
    assert imp.json()["records_staged"] == 1

    queue = client.get(
        "/api/v1/admin/collection/review",
        headers=admin_headers,
        params={"review_status": "PENDING_REVIEW"},
    )
    assert queue.status_code == 200
    item = next(
        (i for i in queue.json()["items"] if suffix in i["extracted_data"]["title"]),
        None,
    )
    assert item is not None
    assert item["extracted_data"]["application_url"] == apply_url

    approve = client.post(
        f"/api/v1/admin/collection/review/{item['id']}/approve",
        headers=admin_headers,
        json={"publish": True},
    )
    assert approve.status_code == 200, approve.text
    sch = approve.json()["scholarship"]
    assert sch["official_url"] == info_url
    assert sch["application_url"] == apply_url
    assert sch["is_published"] is True
    assert sch["verification_status"] == "VERIFIED"
