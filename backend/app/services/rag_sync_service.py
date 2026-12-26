import logging
from datetime import datetime

from app.repositories.ai_repository import (
    ai_knowledge_collection,
    deactivate_chunks_by_document_key,
)
from app.repositories.scholarship_repository import get_scholarship_by_id
from app.repositories.source_repository import get_source_by_id
from app.schemas.ai_knowledge import KnowledgeDocType, KnowledgeIngestRequest
from app.services.knowledge_ingestion_service import ingest_knowledge_document

logger = logging.getLogger("eduscholar.rag_sync")


def deactivate_scholarship_knowledge(scholarship_id: str) -> int:
    """Deactivate all active knowledge chunks linked to a scholarship."""
    active_keys = ai_knowledge_collection.distinct(
        "document_key",
        {"scholarship_id": scholarship_id, "is_active": True},
    )
    total = 0
    for key in active_keys:
        total += deactivate_chunks_by_document_key(key)
    return total


def deactivate_source_knowledge(source_id: str) -> int:
    """Deactivate all active knowledge chunks linked to a source."""
    active_keys = ai_knowledge_collection.distinct(
        "document_key",
        {"source_id": source_id, "is_active": True},
    )
    total = 0
    for key in active_keys:
        total += deactivate_chunks_by_document_key(key)
    return total


def _build_canonical_scholarship_text(scholarship: dict) -> str:
    start_date = scholarship.get("application_start_date")
    deadline = scholarship.get("application_deadline")

    lines: list[str] = [
        f"Scholarship Title: {scholarship['title']}",
        f"Provider: {scholarship['provider']}",
    ]
    if start_date:
        lines.append(
            f"Application Start Date: {start_date.date().isoformat() if isinstance(start_date, datetime) else start_date}"
        )
    if deadline:
        lines.append(
            f"Application Deadline: {deadline.date().isoformat() if isinstance(deadline, datetime) else deadline}"
        )
    if scholarship.get("amount") is not None:
        lines.append(f"Amount (INR): {scholarship['amount']}")
    if scholarship.get("official_url"):
        lines.append(f"Official Information URL: {scholarship['official_url']}")
    if scholarship.get("application_url"):
        lines.append(f"Application Portal URL: {scholarship['application_url']}")
    if scholarship.get("category"):
        lines.append(f"Category: {scholarship['category']}")
    if scholarship.get("education_level"):
        lines.append(f"Education Level: {scholarship['education_level']}")
    if scholarship.get("state"):
        lines.append(f"State: {scholarship['state']}")

    criteria = scholarship.get("eligibility_criteria") or {}
    if isinstance(criteria, dict) and criteria:
        crit_parts = [f"{k}: {v}" for k, v in criteria.items() if v is not None and v != ""]
        if crit_parts:
            lines.append("Eligibility Criteria: " + "; ".join(crit_parts))

    if scholarship.get("description"):
        lines.append(f"Description: {scholarship['description']}")

    return "\n".join(lines).strip()


def sync_scholarship_to_rag(
    scholarship_id: str,
    *,
    actor_id: str = "system",
) -> dict[str, int]:
    """
    Keep `ai_knowledge_documents` strictly synchronized with `scholarships`:
    - Published + non-archived + VERIFIED scholarship backed by a VERIFIED source -> ingest/update.
    - Otherwise (draft, archived, deleted, or unverified) -> deactivate obsolete chunks.
    """
    scholarship = get_scholarship_by_id(scholarship_id)
    if (
        scholarship is None
        or scholarship.get("is_published") is not True
        or scholarship.get("is_archived") is True
        or (scholarship.get("verification_status") or "UNVERIFIED") != "VERIFIED"
    ):
        deactivated = deactivate_scholarship_knowledge(scholarship_id)
        return {"ingested": 0, "deactivated": deactivated}

    source_id = scholarship.get("source_id")
    if not source_id:
        deactivated = deactivate_scholarship_knowledge(scholarship_id)
        return {"ingested": 0, "deactivated": deactivated}

    source = get_source_by_id(source_id)
    if source is None or (source.get("verification_status") or "UNVERIFIED") != "VERIFIED":
        deactivated = deactivate_scholarship_knowledge(scholarship_id)
        return {"ingested": 0, "deactivated": deactivated}

    ingested = 0
    deactivated = 0
    last_verified_at = scholarship.get("last_verified_at")
    source_url = (scholarship.get("official_url") or source.get("official_url") or "").strip()

    try:
        main_res = ingest_knowledge_document(
            KnowledgeIngestRequest(
                doc_type=KnowledgeDocType.SCHOLARSHIP,
                title=scholarship["title"],
                content=_build_canonical_scholarship_text(scholarship),
                source_id=source_id,
                scholarship_id=scholarship_id,
                source_url=source_url or None,
                last_verified_at=last_verified_at,
            ),
            actor_id=actor_id,
        )
        ingested += int(main_res.get("chunks_created", 0))
        deactivated += int(main_res.get("chunks_deactivated", 0))

        req_docs = scholarship.get("required_documents")
        if isinstance(req_docs, list) and req_docs:
            docs_text = (
                f"Required documents for {scholarship['title']}:\n"
                + "\n".join(f"- {item.strip()}" for item in req_docs if str(item).strip())
            )
            if len(docs_text.strip()) >= 10:
                doc_res = ingest_knowledge_document(
                    KnowledgeIngestRequest(
                        doc_type=KnowledgeDocType.REQUIRED_DOCUMENTS,
                        title=f"{scholarship['title']} - Required Documents",
                        content=docs_text,
                        source_id=source_id,
                        scholarship_id=scholarship_id,
                        source_url=source_url or None,
                        last_verified_at=last_verified_at,
                    ),
                    actor_id=actor_id,
                )
                ingested += int(doc_res.get("chunks_created", 0))
                deactivated += int(doc_res.get("chunks_deactivated", 0))

        instructions = scholarship.get("application_instructions")
        if isinstance(instructions, str) and len(instructions.strip()) >= 10:
            inst_res = ingest_knowledge_document(
                KnowledgeIngestRequest(
                    doc_type=KnowledgeDocType.APPLICATION_INSTRUCTION,
                    title=f"{scholarship['title']} - Application Instructions",
                    content=instructions.strip(),
                    source_id=source_id,
                    scholarship_id=scholarship_id,
                    source_url=source_url or None,
                    last_verified_at=last_verified_at,
                ),
                actor_id=actor_id,
            )
            ingested += int(inst_res.get("chunks_created", 0))
            deactivated += int(inst_res.get("chunks_deactivated", 0))
    except Exception:
        logger.exception("RAG sync failed for scholarship_id=%s", scholarship_id)

    return {"ingested": ingested, "deactivated": deactivated}
