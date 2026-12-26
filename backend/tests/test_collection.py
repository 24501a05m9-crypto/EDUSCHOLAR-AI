from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from bson import ObjectId
from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.security import hash_password
from app.db.mongodb import database
from app.main import app
from app.repositories.ai_repository import ai_knowledge_collection
from app.repositories.collection_repository import (
    collection_runs_collection,
    review_queue_collection,
)
from app.repositories.scholarship_repository import scholarships_collection
from app.repositories.user_repository import users_collection
from app.services.collection_service import (
    expire_past_deadline_scholarships,
    run_collection_for_source,
)
from app.services.collectors import (
    CollectorError,
    parse_nsp_all_scholarships_html,
    parse_rss_or_atom,
    validate_public_fetch_url,
)
from app.services.notification_scheduler import run_collection_scheduler_tick
from app.services.rag_service import retrieve_verified_knowledge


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
        "name": f"Official Source {suffix}",
        "official_url": f"https://official-{suffix}.example.gov.in/api/scholarships",
        "organization": "Govt Education Dept",
        "category": "CENTRAL_GOVERNMENT",
        "collection_method": "OFFICIAL_API",
        "status": "ACTIVE",
        "verification_status": "VERIFIED",
        "auto_collect_enabled": False,
    }
    payload.update(overrides)
    resp = client.post("/api/v1/admin/sources/", headers=admin_headers, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_ssrf_and_xxe_guards():
    for bad_url in (
        "http://127.0.0.1:8000/admin",
        "http://localhost/secret",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://user:pass@example.gov.in/feed",
        "file:///etc/passwd",
    ):
        with pytest.raises(CollectorError) as exc:
            validate_public_fetch_url(bad_url)
        assert exc.value.blocked_by_policy is True

    with pytest.raises(CollectorError):
        parse_rss_or_atom(
            '<!DOCTYPE foo [<!ENTITY xxe "secret">]><rss><channel></channel></rss>',
            source_url="https://example.gov.in/rss",
            source_name="Evil Feed",
        )


def test_parsers_extract_only_explicit_fields_and_respect_policies():
    sample_nsp = """
    <div class="row mb-4 border-1 border-bottom">
      <div class="col-md-2"></div>
      <div class="col-md-10">
        <h6>AICTE - Swanath Scholarship Scheme (Technical Degree)</h6>
        <!-- <h6>by All India Council For Technical Education</h6> -->
        <span>Scheme Open from : 01-06-2026</span>
        <span>Student Application Open till : 31-12-2026</span>
        <a href="https://scholarships.gov.in/public/schemeGuidelines/AICTE/AICTE_3039_G.pdf">Specifications</a>
        <a href="https://scholarships.gov.in/public/schemeGuidelines/AICTE/AICTE_3039_F.pdf">FAQ</a>
      </div>
    </div>
    """
    records = parse_nsp_all_scholarships_html(
        sample_nsp,
        base_url="https://scholarships.gov.in/All-Scholarships",
    )
    assert len(records) == 1
    assert "Swanath" in records[0]["title"]
    assert records[0]["provider"] == "All India Council For Technical Education"
    assert records[0]["amount"] is None  # Never fabricated!
    assert records[0]["application_start_date"] == date(2026, 6, 1)
    assert records[0]["application_deadline"] == date(2026, 12, 31)
    assert records[0]["official_url"].endswith("AICTE_3039_G.pdf")

    sample_rss = """<?xml version="1.0"?>
    <rss version="2.0"><channel><item>
      <title>National Merit Notice</title>
      <link>https://example.gov.in/merit</link>
      <description>Applications close on 2027-01-20.</description>
    </item></channel></rss>"""
    rss_records = parse_rss_or_atom(
        sample_rss, source_url="https://example.gov.in/rss", source_name="NSP RSS"
    )
    assert len(rss_records) == 1
    assert rss_records[0]["application_deadline"] == date(2027, 1, 20)
    assert rss_records[0]["amount"] is None


def test_collection_robots_and_captcha_safeguards():
    assert database.name == "eduscholar_test_db"
    client = TestClient(app)
    admin_id, admin_headers = _create_user_and_token(client, "ADMIN", "col_pol_admin")

    # robots.txt Disallow: / -> SKIPPED safely
    src_robots = _create_source(
        client,
        admin_headers,
        official_url="https://blocked.example.gov.in/schemes",
        collection_method="PERMITTED_WEBSITE_MONITORING",
    )

    def robots_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, headers={"content-type": "text/plain"}, text="User-agent: *\nDisallow: /")
        return httpx.Response(200, text="<html></html>")

    run1 = run_collection_for_source(
        src_robots["id"],
        actor_id=admin_id,
        transport=httpx.MockTransport(robots_handler),
        skip_ssrf_check=True,
    )
    assert run1["status"] == "SKIPPED"
    assert "robots.txt" in run1["notes"]

    # CAPTCHA page -> SKIPPED safely without attempting bypass
    src_captcha = _create_source(
        client,
        admin_headers,
        official_url="https://captcha.example.gov.in/schemes",
        collection_method="PERMITTED_WEBSITE_MONITORING",
    )

    def captcha_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text="<html><div class='cf-turnstile'>Verify you are human</div></html>")

    run2 = run_collection_for_source(
        src_captcha["id"],
        actor_id=admin_id,
        transport=httpx.MockTransport(captcha_handler),
        skip_ssrf_check=True,
    )
    assert run2["status"] == "SKIPPED"
    assert "captcha" in run2["notes"].lower()


def test_full_collection_staging_dedupe_conflict_approval_rag_sync_and_expiry():
    assert database.name == "eduscholar_test_db"
    client = TestClient(app)
    suffix = uuid4().hex[:6]
    admin_id, admin_headers = _create_user_and_token(client, "ADMIN", "col_flow_admin")
    _, student_headers = _create_user_and_token(client, "STUDENT", "col_flow_student")

    src = _create_source(
        client,
        admin_headers,
        official_url=f"https://api-{suffix}.example.gov.in/scholarships",
        collection_method="OFFICIAL_API",
        verification_status="VERIFIED",
    )

    future_deadline = (date.today() + timedelta(days=25)).isoformat()
    payload_json = {
        "items": [
            {
                "title": f"India STEM Verified Award {suffix}",
                "provider": "Department of Science",
                "description": f"Official STEM grant {suffix} for undergraduate students.",
                "amount": 55000,
                "category": "Merit",
                "education_level": "Undergraduate",
                "state": "Karnataka",
                "official_url": f"https://api-{suffix}.example.gov.in/stem-award",
                "application_deadline": future_deadline,
                "required_documents": ["Income Certificate", "Marksheet"],
                "application_instructions": "Apply online through the official portal.",
            }
        ]
    }

    def api_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload_json)

    # First run stages item into PENDING_REVIEW (never auto-publishes by default)
    run1 = run_collection_for_source(
        src["id"],
        actor_id=admin_id,
        transport=httpx.MockTransport(api_handler),
        skip_ssrf_check=True,
    )
    assert run1["status"] == "SUCCESS"
    assert run1["records_fetched"] == 1
    assert run1["records_staged"] == 1

    # Duplicate re-run does NOT duplicate pending review queue items
    run2 = run_collection_for_source(
        src["id"],
        actor_id=admin_id,
        transport=httpx.MockTransport(api_handler),
        skip_ssrf_check=True,
    )
    assert run2["records_staged"] == 0
    assert run2["duplicates_detected"] == 1
    assert review_queue_collection.count_documents({"source_id": src["id"], "review_status": "PENDING_REVIEW"}) == 1

    # Approve via admin API -> creates VERIFIED+published scholarship and syncs RAG!
    q_resp = client.get(f"/api/v1/admin/collection/review?source_id={src['id']}", headers=admin_headers)
    assert q_resp.status_code == 200
    review_id = q_resp.json()["items"][0]["id"]

    # Student cannot approve
    assert (
        client.post(
            f"/api/v1/admin/collection/review/{review_id}/approve",
            headers=student_headers,
            json={"publish": True},
        ).status_code
        == 403
    )

    approve = client.post(
        f"/api/v1/admin/collection/review/{review_id}/approve",
        headers=admin_headers,
        json={"publish": True, "review_notes": "Verified against official PDF."},
    )
    assert approve.status_code == 200, approve.text
    sch_id = approve.json()["scholarship"]["id"]
    assert approve.json()["scholarship"]["verification_status"] == "VERIFIED"
    assert approve.json()["scholarship"]["is_published"] is True
    assert approve.json()["rag_sync"]["ingested"] >= 1

    # Verify RAG retrieval immediately finds the synced scholarship chunks
    hits = retrieve_verified_knowledge(f"India STEM Verified Award {suffix}", source_id=src["id"])
    assert len(hits) >= 1
    assert hits[0].scholarship_id == sch_id

    # Conflicting extracted update (amount changed) must NEVER overwrite VERIFIED scholarship
    payload_json["items"][0]["amount"] = 999999
    run3 = run_collection_for_source(
        src["id"],
        actor_id=admin_id,
        transport=httpx.MockTransport(api_handler),
        skip_ssrf_check=True,
    )
    assert run3["records_staged"] == 1
    sch_after = scholarships_collection.find_one({"_id": ObjectId(sch_id)})
    assert sch_after["amount"] == 55000  # Original verified amount preserved!
    conflict = review_queue_collection.find_one({"source_id": src["id"], "review_status": "PENDING_REVIEW"})
    assert conflict["change_type"] == "UPDATE_CONFLICT"
    assert conflict["matched_scholarship_id"] == sch_id

    # Rejecting conflict keeps verified scholarship intact
    rej = client.post(
        f"/api/v1/admin/collection/review/{str(conflict['_id'])}/reject",
        headers=admin_headers,
        json={"review_notes": "Unconfirmed amount change; rejecting."},
    )
    assert rej.status_code == 200
    assert rej.json()["review_status"] == "REJECTED"

    # CSV import stages safely without auto-publishing
    csv_body = (
        "title,provider,description,amount,application_deadline,official_url\n"
        f"CSV Imported Scholarship {suffix},State Trust,CSV description,25000,{future_deadline},https://csv-{suffix}.example.gov.in\n"
    )
    csv_resp = client.post(
        f"/api/v1/admin/collection/sources/{src['id']}/import-csv",
        headers={**admin_headers, "Content-Type": "text/csv"},
        content=csv_body.encode("utf-8"),
    )
    assert csv_resp.status_code == 201, csv_resp.text
    assert csv_resp.json()["records_staged"] == 1

    # Expiry check archives past-deadline scholarship and deactivates its RAG chunks
    past_date = datetime.now(timezone.utc) - timedelta(days=5)
    scholarships_collection.update_one(
        {"_id": ObjectId(sch_id)},
        {"$set": {"application_deadline": past_date}},
    )
    exp = expire_past_deadline_scholarships(actor_id=admin_id)
    assert exp["archived"] >= 1
    assert exp["chunks_deactivated"] >= 1
    assert scholarships_collection.find_one({"_id": ObjectId(sch_id)})["is_archived"] is True
    assert ai_knowledge_collection.count_documents({"scholarship_id": sch_id, "is_active": True}) == 0
    assert retrieve_verified_knowledge(f"India STEM Verified Award {suffix}", source_id=src["id"]) == []
    assert collection_runs_collection.count_documents({"source_id": src["id"]}) >= 4


def test_collection_status_and_scheduler_tick():
    client = TestClient(app)
    _, admin_headers = _create_user_and_token(client, "ADMIN", "col_st_admin")
    resp = client.get("/api/v1/admin/collection/status", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "scheduler_enabled" in body
    assert "pending_review_count" in body
    assert run_collection_scheduler_tick(force=False) is False
