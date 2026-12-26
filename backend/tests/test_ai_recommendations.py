from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db.mongodb import database
from app.main import app
from app.repositories.ai_recommendation_repository import ai_recommendations_collection
from app.repositories.scholarship_repository import scholarships_collection
from app.repositories.user_repository import users_collection
from app.services.ai_recommendation_service import get_student_recommendations
from app.services.groq_client import GroqCompletionResult, GroqTimeoutError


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


def _create_student_profile(client: TestClient, headers: dict, payload: dict) -> dict:
    resp = client.post("/api/v1/students/profile", headers=headers, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_scholarship(client: TestClient, admin_headers: dict, payload: dict) -> dict:
    resp = client.post("/api/v1/scholarships/", headers=admin_headers, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _clear_catalog():
    assert database.name == "eduscholar_test_db"
    scholarships_collection.delete_many({})
    ai_recommendations_collection.delete_many({})


def test_recommendations_auth_and_impersonation_protection():
    client = TestClient(app)

    assert client.get("/api/v1/ai/recommendations").status_code == 401
    assert client.post("/api/v1/ai/recommendations/refresh").status_code == 401

    _, admin_headers = _create_user_and_token(client, "ADMIN", "rec_admin_blk")
    assert client.get("/api/v1/ai/recommendations", headers=admin_headers).status_code == 403
    assert client.post("/api/v1/ai/recommendations/refresh", headers=admin_headers).status_code == 403

    _, student_headers = _create_user_and_token(client, "STUDENT", "rec_imp_stu")
    _create_student_profile(client, student_headers, {"state": "Karnataka"})

    assert (
        client.get(
            "/api/v1/ai/recommendations?student_id=507f1f77bcf86cd799439011",
            headers=student_headers,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/ai/recommendations/refresh?student_id=507f1f77bcf86cd799439011",
            headers=student_headers,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/ai/recommendations/refresh",
            headers=student_headers,
            json={"student_id": "507f1f77bcf86cd799439011"},
        ).status_code
        == 422
    )


def test_recommendations_empty_catalog_and_missing_profile():
    _clear_catalog()
    client = TestClient(app)

    _, no_profile_headers = _create_user_and_token(client, "STUDENT", "rec_noprof")
    assert client.get("/api/v1/ai/recommendations", headers=no_profile_headers).status_code == 404

    _, stu_headers = _create_user_and_token(client, "STUDENT", "rec_empty")
    _create_student_profile(client, stu_headers, {"state": "Karnataka"})

    resp = client.get("/api/v1/ai/recommendations", headers=stu_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["items"] == []
    assert body["refreshed"] is False
    assert body["generated_at"]
    assert body["disclaimer"]


def test_recommendations_eligibility_first_ranking_filtering_and_integrity():
    _clear_catalog()
    client = TestClient(app)
    suffix = uuid4().hex[:6]

    _, admin_headers = _create_user_and_token(client, "ADMIN", "rec_admin")
    _, stu_headers = _create_user_and_token(client, "STUDENT", "rec_student")

    src = client.post(
        "/api/v1/admin/sources/",
        headers=admin_headers,
        json={
            "name": f"Rec Source {suffix}",
            "official_url": f"https://rec-{suffix}.example.gov.in",
            "organization": "Govt Education Dept",
            "category": "CENTRAL_GOVERNMENT",
            "collection_method": "MANUAL_IMPORT",
            "status": "ACTIVE",
            "verification_status": "VERIFIED",
        },
    ).json()

    # Profile intentionally omits academic_percentage so one scholarship is INCOMPLETE
    student_profile = _create_student_profile(
        client,
        stu_headers,
        {
            "state": "Karnataka",
            "district": "Bengaluru",
            "category": "OBC",
            "education_level": "Undergraduate",
            "course": "B.Tech",
            "annual_family_income": 200000,
        },
    )

    verified_ts = datetime(2026, 12, 18, 9, 30, tzinfo=timezone.utc)

    # 1. Eligible, verified, B.Tech, closing in 5 days -> should rank #1
    sch_eligible_top = _create_scholarship(
        client,
        admin_headers,
        {
            "title": f"Karnataka B.Tech Urgent Grant {suffix}",
            "provider": "State Tech Board",
            "description": "Grant for Undergraduate B.Tech OBC students in Karnataka.",
            "amount": 50000,
            "category": "OBC",
            "education_level": "Undergraduate",
            "state": "Karnataka",
            "official_url": f"https://rec-{suffix}.example.gov.in/btech-urgent",
            "application_deadline": (date.today() + timedelta(days=5)).isoformat(),
            "eligibility_criteria": {
                "course": "B.Tech",
                "max_family_income": 300000,
            },
            "is_published": True,
            "verification_status": "VERIFIED",
            "source_id": src["id"],
            "last_verified_at": verified_ts.isoformat(),
        },
    )

    # Ingest verified KB doc to boost top scholarship
    kb = client.post(
        "/api/v1/admin/ai/knowledge/ingest",
        headers=admin_headers,
        json={
            "doc_type": "SCHOLARSHIP",
            "title": sch_eligible_top["title"],
            "content": (
                f"Karnataka B.Tech OBC Undergraduate scholarship {suffix} "
                "with verified portal submission."
            ),
            "source_id": src["id"],
            "scholarship_id": sch_eligible_top["id"],
        },
    )
    assert kb.status_code == 201, kb.text

    # 2. Eligible, unverified, later deadline -> should rank below #1 and have last_verified=None
    sch_eligible_unv = _create_scholarship(
        client,
        admin_headers,
        {
            "title": f"All India General Support {suffix}",
            "provider": "Education Trust",
            "description": "Open scholarship support.",
            "amount": 20000,
            "official_url": f"https://unv-{suffix}.example.org/support",
            "application_deadline": (date.today() + timedelta(days=60)).isoformat(),
            "is_published": True,
            "verification_status": "UNVERIFIED",
            "last_verified_at": verified_ts.isoformat(),  # must NOT be surfaced while UNVERIFIED
        },
    )

    # 3. Incomplete (requires academic_percentage which student lacks)
    sch_incomplete = _create_scholarship(
        client,
        admin_headers,
        {
            "title": f"Merit Percentage Award {suffix}",
            "provider": "Merit Council",
            "description": "Requires minimum academic percentage.",
            "amount": 40000,
            "state": "Karnataka",
            "education_level": "Undergraduate",
            "application_deadline": (date.today() + timedelta(days=15)).isoformat(),
            "eligibility_criteria": {"min_percentage": 75},
            "is_published": True,
            "verification_status": "VERIFIED",
            "source_id": src["id"],
            "last_verified_at": verified_ts.isoformat(),
        },
    )

    # 4. Unmatched (requires Tamil Nadu & income <= 100000) -> must rank last with relevance_score=None
    sch_unmatched = _create_scholarship(
        client,
        admin_headers,
        {
            "title": f"Tamil Nadu Exclusive Fellowship {suffix}",
            "provider": "TN Dept",
            "description": "Only for Tamil Nadu residents.",
            "amount": 90000,
            "state": "Tamil Nadu",
            "application_deadline": (date.today() + timedelta(days=3)).isoformat(),
            "eligibility_criteria": {"max_family_income": 100000},
            "is_published": True,
            "verification_status": "VERIFIED",
            "source_id": src["id"],
            "last_verified_at": verified_ts.isoformat(),
        },
    )

    # 5. Unpublished & Archived -> must NOT appear at all
    sch_unpub = _create_scholarship(
        client,
        admin_headers,
        {
            "title": f"Draft Hidden Scholarship {suffix}",
            "provider": "Draft Org",
            "description": "Should never appear.",
            "amount": 99999,
            "state": "Karnataka",
            "application_deadline": (date.today() + timedelta(days=10)).isoformat(),
            "is_published": False,
        },
    )
    sch_arch = _create_scholarship(
        client,
        admin_headers,
        {
            "title": f"Archived Hidden Scholarship {suffix}",
            "provider": "Archive Org",
            "description": "Should never appear.",
            "amount": 99999,
            "state": "Karnataka",
            "application_deadline": (date.today() + timedelta(days=10)).isoformat(),
            "is_published": True,
        },
    )
    client.put(
        f"/api/v1/scholarships/{sch_arch['id']}",
        headers=admin_headers,
        json={"is_archived": True},
    )

    resp = client.get("/api/v1/ai/recommendations", headers=stu_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["refreshed"] is False
    items = body["items"]

    # Exactly 4 published, non-archived scholarships, no duplicates
    ids = [i["scholarship_id"] for i in items]
    assert len(ids) == len(set(ids)) == 4
    assert sch_unpub["id"] not in ids
    assert sch_arch["id"] not in ids

    # Strict eligibility-first order: ELIGIBLE -> ELIGIBLE -> INCOMPLETE -> UNMATCHED
    assert [i["eligibility_status"] for i in items] == [
        "ELIGIBLE",
        "ELIGIBLE",
        "INCOMPLETE",
        "UNMATCHED",
    ]
    assert items[0]["scholarship_id"] == sch_eligible_top["id"]
    assert items[1]["scholarship_id"] == sch_eligible_unv["id"]
    assert items[2]["scholarship_id"] == sch_incomplete["id"]
    assert items[3]["scholarship_id"] == sch_unmatched["id"]

    # Top match score > second match score; citation & official URL integrity
    assert items[0]["relevance_score"] > items[1]["relevance_score"]
    assert items[0]["official_url"] == sch_eligible_top["official_url"]
    assert items[0]["last_verified"] is not None
    assert "verified knowledge-base" in items[0]["explanation"].lower()

    # Unverified scholarship must NOT expose fabricated/unverified last_verified timestamp
    assert items[1]["official_url"] == sch_eligible_unv["official_url"]
    assert items[1]["last_verified"] is None
    assert "unverified" in items[1]["explanation"].lower()

    # Incomplete clearly explains missing field
    assert "academic_percentage" in items[2]["explanation"]
    assert items[2]["relevance_score"] is not None

    # Ineligible scholarship never has a relevance score and clearly explains failure
    assert items[3]["relevance_score"] is None
    assert "not eligible" in items[3]["explanation"].lower()

    # Subsequent GET returns cached doc (same generated_at, single document in Mongo)
    cached_resp = client.get("/api/v1/ai/recommendations", headers=stu_headers)
    assert cached_resp.status_code == 200
    assert cached_resp.json()["generated_at"] == body["generated_at"]
    assert ai_recommendations_collection.count_documents({"student_id": student_profile["id"]}) == 1

    # Explicit POST refresh forces recomputation with refreshed=True without duplicating cache
    refreshed = client.post("/api/v1/ai/recommendations/refresh", headers=stu_headers)
    assert refreshed.status_code == 200
    assert refreshed.json()["refreshed"] is True
    assert ai_recommendations_collection.count_documents({"student_id": student_profile["id"]}) == 1

    # Updating student profile triggers automatic recalculation on next GET
    upd = client.put(
        "/api/v1/students/profile",
        headers=stu_headers,
        json={"academic_percentage": 85.0},
    )
    assert upd.status_code == 200
    after_upd = client.get("/api/v1/ai/recommendations", headers=stu_headers)
    assert after_upd.status_code == 200
    by_id = {i["scholarship_id"]: i for i in after_upd.json()["items"]}
    assert by_id[sch_incomplete["id"]]["eligibility_status"] == "ELIGIBLE"


def test_recommendations_student_isolation_and_groq_fallback():
    _clear_catalog()
    client = TestClient(app)
    suffix = uuid4().hex[:6]

    _, admin_headers = _create_user_and_token(client, "ADMIN", "rec_iso_admin")
    stu_a_user_id, stu_a_headers = _create_user_and_token(client, "STUDENT", "rec_iso_a")
    stu_b_user_id, stu_b_headers = _create_user_and_token(client, "STUDENT", "rec_iso_b")

    prof_a = _create_student_profile(client, stu_a_headers, {"state": "Kerala"})
    prof_b = _create_student_profile(client, stu_b_headers, {"state": "Rajasthan"})

    sch_kerala = _create_scholarship(
        client,
        admin_headers,
        {
            "title": f"Kerala Merit {suffix}",
            "provider": "Kerala Dept",
            "description": "Kerala only",
            "amount": 30000,
            "state": "Kerala",
            "application_deadline": (date.today() + timedelta(days=20)).isoformat(),
            "is_published": True,
        },
    )

    resp_a = client.get("/api/v1/ai/recommendations", headers=stu_a_headers)
    resp_b = client.get("/api/v1/ai/recommendations", headers=stu_b_headers)
    assert resp_a.status_code == 200 and resp_b.status_code == 200

    assert resp_a.json()["items"][0]["eligibility_status"] == "ELIGIBLE"
    assert resp_b.json()["items"][0]["eligibility_status"] == "UNMATCHED"
    assert resp_b.json()["items"][0]["relevance_score"] is None

    assert ai_recommendations_collection.count_documents({"student_id": prof_a["id"]}) == 1
    assert ai_recommendations_collection.count_documents({"student_id": prof_b["id"]}) == 1

    # Mocked Groq polisher updates explanation text only, never status/score/URL
    class _MockGroq:
        def __init__(self, content=None, error=None, finish_reason="stop"):
            self.content = content
            self.error = error
            self.finish_reason = finish_reason

        def chat_completion(self, messages, **kwargs):
            if self.error:
                raise self.error
            return GroqCompletionResult(
                content=self.content,
                model="openai/gpt-oss-120b",
                finish_reason=self.finish_reason,
            )

    polished = get_student_recommendations(
        user_id=stu_a_user_id,
        force_refresh=True,
        groq_client=_MockGroq(content="Clear polished match summary for Kerala Merit."),
        enhance_explanations=True,
    )
    assert polished.items[0].scholarship_id == sch_kerala["id"]
    assert polished.items[0].eligibility_status == "ELIGIBLE"
    assert polished.items[0].explanation == "Clear polished match summary for Kerala Merit."

    # Truncated Groq output (finish_reason="length") falls back to deterministic explanation
    truncated_fallback = get_student_recommendations(
        user_id=stu_a_user_id,
        force_refresh=True,
        groq_client=_MockGroq(content="You are eligible, and meet the", finish_reason="length"),
        enhance_explanations=True,
    )
    assert "eligible:" in truncated_fallback.items[0].explanation.lower()

    # Groq failure falls back safely to deterministic explanation
    fallback = get_student_recommendations(
        user_id=stu_a_user_id,
        force_refresh=True,
        groq_client=_MockGroq(error=GroqTimeoutError()),
        enhance_explanations=True,
    )
    assert fallback.items[0].eligibility_status == "ELIGIBLE"
    assert "eligible:" in fallback.items[0].explanation.lower()

    # Ensure student B's cache was untouched by student A's refresh
    b_cached = ai_recommendations_collection.find_one({"student_id": prof_b["id"]})
    assert b_cached["user_id"] == stu_b_user_id
    assert b_cached["items"][0]["eligibility_status"] == "UNMATCHED"
