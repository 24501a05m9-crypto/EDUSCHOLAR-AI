from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from bson import ObjectId
from fastapi.testclient import TestClient
import pytest

from app.core.security import hash_password
from app.db.mongodb import database
from app.main import app
from app.repositories.ai_repository import ai_knowledge_collection
from app.repositories.scholarship_repository import (
    scholarships_collection,
    serialize_scholarship,
)
from app.repositories.source_repository import sources_collection
from app.repositories.user_repository import users_collection
from app.schemas.ai_knowledge import KnowledgeDocType
from app.services.knowledge_ingestion_service import chunk_text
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
    token = login.json()["access_token"]
    return str(res.inserted_id), {"Authorization": f"Bearer {token}"}


def _create_source(
    client: TestClient,
    admin_headers: dict,
    *,
    name: str,
    url: str,
    verification_status: str = "VERIFIED",
) -> dict:
    resp = client.post(
        "/api/v1/admin/sources/",
        headers=admin_headers,
        json={
            "name": name,
            "official_url": url,
            "organization": f"{name} Org",
            "category": "CENTRAL_GOVERNMENT",
            "collection_method": "MANUAL_IMPORT",
            "status": "ACTIVE",
            "verification_status": verification_status,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_scholarship(
    client: TestClient,
    admin_headers: dict,
    *,
    title: str,
    source_id: str | None = None,
    verification_status: str = "VERIFIED",
    is_published: bool = True,
    is_archived: bool = False,
    last_verified_at: str | None = None,
    state: str | None = "Karnataka",
    category: str | None = "Merit",
) -> dict:
    payload = {
        "title": title,
        "provider": "Official Education Dept",
        "description": f"Verified details for {title}",
        "amount": 50000,
        "category": category,
        "education_level": "Undergraduate",
        "state": state,
        "official_url": "https://official.example.gov.in/scheme",
        "application_deadline": (date.today() + timedelta(days=30)).isoformat(),
        "is_published": is_published,
        "verification_status": verification_status,
        "source_id": source_id,
        "last_verified_at": last_verified_at,
        "required_documents": ["Income Certificate", "Marksheet"],
        "application_instructions": "Submit online before deadline.",
    }
    resp = client.post("/api/v1/scholarships/", headers=admin_headers, json=payload)
    assert resp.status_code == 201, resp.text
    created = resp.json()
    if is_archived:
        upd = client.put(
            f"/api/v1/scholarships/{created['id']}",
            headers=admin_headers,
            json={"is_archived": True},
        )
        assert upd.status_code == 200
        created = upd.json()
    return created


def test_chunk_text_overlap_and_boundaries():
    paragraph = (
        "Applicants must submit verified income certificates and previous academic marksheets. "
        "All scholarship forms should be completed on the official portal before the closing date. "
    )
    long_text = paragraph * 12  # ~2100 chars
    chunks = chunk_text(long_text, chunk_size=400, chunk_overlap=80)
    assert len(chunks) >= 5
    for c in chunks:
        assert 0 < len(c) <= 400
    # Confirm consecutive chunks share overlapping words
    tail_words = set(chunks[0].split()[-8:])
    head_words = set(chunks[1].split()[:16])
    assert tail_words & head_words, "Expected overlapping content between consecutive chunks"

    # Short text produces a single chunk
    assert chunk_text("Short verified note.", chunk_size=200, chunk_overlap=40) == [
        "Short verified note."
    ]


def test_rag_knowledge_ingestion_lifecycle_and_security():
    assert database.name == "eduscholar_test_db"
    client = TestClient(app)
    suffix = uuid4().hex[:6]

    _, admin_headers = _create_user_and_token(client, "ADMIN", "rag_admin")
    _, student_headers = _create_user_and_token(client, "STUDENT", "rag_student")

    verified_src = _create_source(
        client,
        admin_headers,
        name=f"Verified NSP {suffix}",
        url=f"https://nsp-{suffix}.example.gov.in",
        verification_status="VERIFIED",
    )
    other_verified_src = _create_source(
        client,
        admin_headers,
        name=f"Other Verified {suffix}",
        url=f"https://other-{suffix}.example.gov.in",
        verification_status="VERIFIED",
    )
    unverified_src = _create_source(
        client,
        admin_headers,
        name=f"Unverified Portal {suffix}",
        url=f"https://unverified-{suffix}.example.org",
        verification_status="UNVERIFIED",
    )
    review_src = _create_source(
        client,
        admin_headers,
        name=f"Review Portal {suffix}",
        url=f"https://review-{suffix}.example.org",
        verification_status="UNDER_REVIEW",
    )

    verified_ts = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    verified_sch = _create_scholarship(
        client,
        admin_headers,
        title=f"Karnataka Merit Award {suffix}",
        source_id=verified_src["id"],
        verification_status="VERIFIED",
        is_published=True,
        last_verified_at=verified_ts.isoformat(),
    )

    # 1. Student denied on all admin knowledge routes
    assert (
        client.post(
            "/api/v1/admin/ai/knowledge/ingest",
            headers=student_headers,
            json={
                "doc_type": "FAQ",
                "title": "Blocked Student FAQ",
                "content": "Students cannot ingest knowledge documents.",
                "source_id": verified_src["id"],
            },
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/ai/knowledge/", headers=student_headers).status_code == 403

    # 2. UNVERIFIED and UNDER_REVIEW sources rejected & never auto-upgraded
    for bad_src, expected_status in (
        (unverified_src, "UNVERIFIED"),
        (review_src, "UNDER_REVIEW"),
    ):
        resp = client.post(
            "/api/v1/admin/ai/knowledge/ingest",
            headers=admin_headers,
            json={
                "doc_type": "GUIDELINE",
                "title": f"Bad Guideline {expected_status}",
                "content": "This should be rejected because source is not verified.",
                "source_id": bad_src["id"],
            },
        )
        assert resp.status_code == 400
        assert expected_status in resp.json()["detail"]
        refreshed = sources_collection.find_one({"_id": ObjectId(bad_src["id"])})
        assert refreshed["verification_status"] == expected_status

    # 3. Source ownership mismatch rejected
    mismatch = client.post(
        "/api/v1/admin/ai/knowledge/ingest",
        headers=admin_headers,
        json={
            "doc_type": "SCHOLARSHIP",
            "title": f"Mismatch {suffix}",
            "content": "Trying to link scholarship under a different source.",
            "source_id": other_verified_src["id"],
            "scholarship_id": verified_sch["id"],
        },
    )
    assert mismatch.status_code == 400

    # 4. Ingest multi-chunk verified document
    long_content = (
        f"Official guideline for Karnataka Merit Award {suffix}. "
        "Required documents include domicile proof, annual family income certificate, "
        "and verified college marksheet. Applicants must apply online before closing date. "
    ) * 5
    ingest_payload = {
        "doc_type": "REQUIRED_DOCUMENTS",
        "title": f"Required Documents {suffix}",
        "content": long_content,
        "source_id": verified_src["id"],
        "scholarship_id": verified_sch["id"],
        "chunk_size": 300,
        "chunk_overlap": 60,
    }
    first = client.post(
        "/api/v1/admin/ai/knowledge/ingest",
        headers=admin_headers,
        json=ingest_payload,
    )
    assert first.status_code == 201, first.text
    first_data = first.json()
    assert first_data["status"] == "INGESTED"
    assert first_data["chunks_created"] >= 3
    assert first_data["chunks_deactivated"] == 0

    # 5. Duplicate ingestion returns UNCHANGED with no duplicate chunks
    dup = client.post(
        "/api/v1/admin/ai/knowledge/ingest",
        headers=admin_headers,
        json=ingest_payload,
    )
    assert dup.status_code == 201
    dup_data = dup.json()
    assert dup_data["status"] == "UNCHANGED"
    assert dup_data["chunks_created"] == 0
    assert dup_data["chunks_deactivated"] == 0
    assert (
        ai_knowledge_collection.count_documents(
            {"document_key": first_data["document_key"], "is_active": True}
        )
        == first_data["chunks_created"]
    )

    # 6. Replacing document updates content and deactivates outdated chunks
    updated_payload = {
        **ingest_payload,
        "content": (
            f"Updated official checklist for Karnataka Merit Award {suffix}. "
            "Required documents now include Aadhaar verification, bonafide certificate, "
            "bank passbook copy, and semester marksheet."
        ),
    }
    upd = client.post(
        "/api/v1/admin/ai/knowledge/ingest",
        headers=admin_headers,
        json=updated_payload,
    )
    assert upd.status_code == 201
    upd_data = upd.json()
    assert upd_data["status"] == "UPDATED"
    assert upd_data["chunks_deactivated"] == first_data["chunks_created"]
    assert upd_data["chunks_created"] == 1

    # 7. Admin list/get/deactivate endpoints
    # 1 manually ingested REQUIRED_DOCUMENTS doc + 3 auto-synced scholarship docs (SCHOLARSHIP, REQUIRED_DOCUMENTS, APPLICATION_INSTRUCTION)
    listed = client.get(
        f"/api/v1/admin/ai/knowledge/?source_id={verified_src['id']}&is_active=true",
        headers=admin_headers,
    )
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert listed.json()["total"] == 4
    manual_doc = next(i for i in items if i["title"] == f"Required Documents {suffix}")
    active_doc_id = manual_doc["id"]

    single = client.get(
        f"/api/v1/admin/ai/knowledge/{active_doc_id}",
        headers=admin_headers,
    )
    assert single.status_code == 200
    assert single.json()["source_url"] == verified_src["official_url"]

    # 8. Retrieval returns exact MongoDB citations
    results = retrieve_verified_knowledge(
        "bonafide certificate bank passbook required documents",
        top_k=5,
        source_id=verified_src["id"],
        preferred_state="Karnataka",
    )
    assert len(results) >= 1
    hit = results[0]
    assert hit.title == f"Required Documents {suffix}"
    assert hit.source_name == verified_src["name"]
    assert hit.source_url == verified_src["official_url"]
    assert hit.scholarship_id == verified_sch["id"]
    assert "bonafide certificate" in hit.supporting_excerpt.lower()
    assert hit.last_verified_at is not None
    assert hit.last_verified_at.replace(tzinfo=timezone.utc) == verified_ts

    # 9. Admin deactivate excludes deactivated chunk from retrieval
    deact = client.delete(
        f"/api/v1/admin/ai/knowledge/{active_doc_id}",
        headers=admin_headers,
    )
    assert deact.status_code == 200
    after_deact = retrieve_verified_knowledge(
        "bonafide certificate bank passbook",
        source_id=verified_src["id"],
    )
    assert all(r.document_id != active_doc_id for r in after_deact)
    assert all("bank passbook" not in r.supporting_excerpt.lower() for r in after_deact)


def test_retrieval_strictly_excludes_unverified_unpublished_archived_and_legacy():
    assert database.name == "eduscholar_test_db"
    client = TestClient(app)
    suffix = uuid4().hex[:6]

    _, admin_headers = _create_user_and_token(client, "ADMIN", "rag_filter_admin")

    verified_src = _create_source(
        client,
        admin_headers,
        name=f"Filter Verified {suffix}",
        url=f"https://filter-{suffix}.example.gov.in",
        verification_status="VERIFIED",
    )

    pub_verified = _create_scholarship(
        client,
        admin_headers,
        title=f"Visible Verified Scholarship {suffix}",
        source_id=verified_src["id"],
        verification_status="VERIFIED",
        is_published=True,
    )
    unpub_verified = _create_scholarship(
        client,
        admin_headers,
        title=f"Hidden Unpublished Scholarship {suffix}",
        source_id=verified_src["id"],
        verification_status="VERIFIED",
        is_published=False,
    )
    archived_verified = _create_scholarship(
        client,
        admin_headers,
        title=f"Hidden Archived Scholarship {suffix}",
        source_id=verified_src["id"],
        verification_status="VERIFIED",
        is_published=True,
        is_archived=True,
    )

    # Legacy scholarship without verification_status / source_id / new fields
    now = datetime.now(timezone.utc)
    legacy_id = scholarships_collection.insert_one(
        {
            "title": f"Legacy Scholarship {suffix}",
            "provider": "Legacy Provider",
            "description": "Legacy record without verification metadata.",
            "amount": 15000,
            "application_deadline": now + timedelta(days=20),
            "is_published": True,
            "is_archived": False,
            "created_at": now,
            "updated_at": now,
        }
    ).inserted_id
    legacy_doc = scholarships_collection.find_one({"_id": legacy_id})
    serialized_legacy = serialize_scholarship(legacy_doc)
    assert serialized_legacy["verification_status"] == "UNVERIFIED"
    assert serialized_legacy["last_verified_at"] is None
    assert serialized_legacy["source_id"] is None
    assert serialized_legacy["required_documents"] is None
    assert serialized_legacy["application_instructions"] is None

    # Ingesting legacy (unverified) scholarship must be rejected
    legacy_ingest = client.post(
        "/api/v1/admin/ai/knowledge/ingest",
        headers=admin_headers,
        json={
            "doc_type": "SCHOLARSHIP",
            "title": f"Legacy KB {suffix}",
            "content": "Trying to ingest an unverified legacy scholarship.",
            "source_id": verified_src["id"],
            "scholarship_id": str(legacy_id),
        },
    )
    assert legacy_ingest.status_code == 400

    # Ingest valid docs for pub, unpub, and archived scholarships
    keyword = f"uniquekeyword{suffix}"
    for sch in (pub_verified, unpub_verified, archived_verified):
        r = client.post(
            "/api/v1/admin/ai/knowledge/ingest",
            headers=admin_headers,
            json={
                "doc_type": "SCHOLARSHIP",
                "title": sch["title"],
                "content": f"{keyword} scholarship eligibility and stipend details for {sch['title']}.",
                "source_id": verified_src["id"],
                "scholarship_id": sch["id"],
            },
        )
        assert r.status_code == 201, r.text

    # Directly inject rogue UNVERIFIED, UNDER_REVIEW, and missing-status chunks in DB
    for idx, bad_status in enumerate(("UNVERIFIED", "UNDER_REVIEW", None)):
        doc = {
            "document_key": f"rogue-{suffix}-{idx}",
            "content_hash": f"hash-{idx}",
            "doc_type": "FAQ",
            "title": f"Rogue {bad_status}",
            "content": f"{keyword} rogue unverified claim that must never appear.",
            "chunk_index": 0,
            "total_chunks": 1,
            "scholarship_id": None,
            "source_id": verified_src["id"],
            "source_name": verified_src["name"],
            "source_url": verified_src["official_url"],
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        if bad_status is not None:
            doc["verification_status"] = bad_status
        ai_knowledge_collection.insert_one(doc)

    # Also directly inject a chunk pointing to legacy scholarship
    ai_knowledge_collection.insert_one(
        {
            "document_key": f"legacy-chunk-{suffix}",
            "content_hash": "legacy-hash",
            "doc_type": "SCHOLARSHIP",
            "title": f"Legacy Chunk {suffix}",
            "content": f"{keyword} legacy scholarship chunk that must be excluded.",
            "chunk_index": 0,
            "total_chunks": 1,
            "scholarship_id": str(legacy_id),
            "source_id": verified_src["id"],
            "source_name": verified_src["name"],
            "source_url": verified_src["official_url"],
            "verification_status": "VERIFIED",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    )

    results = retrieve_verified_knowledge(keyword, top_k=10)
    assert len(results) == 1
    assert results[0].scholarship_id == pub_verified["id"]
    assert results[0].title == pub_verified["title"]

    # Downgrading the backing source to UNDER_REVIEW immediately blocks retrieval
    upd_src = client.put(
        f"/api/v1/admin/sources/{verified_src['id']}",
        headers=admin_headers,
        json={"verification_status": "UNDER_REVIEW"},
    )
    assert upd_src.status_code == 200
    assert retrieve_verified_knowledge(keyword, top_k=10) == []


def test_rag_rejects_invalid_chunk_overlap():
    client = TestClient(app)
    _, admin_headers = _create_user_and_token(client, "ADMIN", "rag_val_admin")
    resp = client.post(
        "/api/v1/admin/ai/knowledge/ingest",
        headers=admin_headers,
        json={
            "doc_type": "FAQ",
            "title": "Invalid Overlap FAQ",
            "content": "Valid content length for overlap validation check.",
            "source_id": "507f1f77bcf86cd799439011",
            "chunk_size": 300,
            "chunk_overlap": 300,
        },
    )
    assert resp.status_code == 422
