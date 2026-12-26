import hashlib
import re
from datetime import datetime, timezone

from fastapi import HTTPException, status

from app.repositories.ai_repository import (
    deactivate_chunks_by_document_key,
    get_active_chunks_by_document_key,
    insert_knowledge_chunks,
)
from app.repositories.audit_repository import create_audit_log
from app.repositories.scholarship_repository import get_scholarship_by_id
from app.repositories.source_repository import get_source_by_id
from app.schemas.ai_knowledge import KnowledgeIngestRequest


def _normalize_text(text: str) -> str:
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def chunk_text(
    text: str,
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> list[str]:
    """
    Split text into overlapping chunks preferring paragraph, sentence, or word boundaries.
    Guarantees forward progress and never emits empty chunks.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")

    normalized = _normalize_text(text)
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    chunks: list[str] = []
    start = 0
    total_len = len(normalized)

    while start < total_len:
        end = min(start + chunk_size, total_len)

        if end < total_len:
            window = normalized[start:end]
            split_at = -1
            for sep in ("\n\n", ". ", "? ", "! ", "\n", " "):
                pos = window.rfind(sep)
                if pos > chunk_size // 3:
                    split_at = start + pos + len(sep.rstrip())
                    break
            if split_at > start:
                end = split_at

        piece = normalized[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= total_len:
            break

        next_start = max(end - chunk_overlap, start + 1)
        # Snap overlap start forward to a word boundary when convenient
        if next_start < total_len and normalized[next_start - 1] not in (" ", "\n"):
            space_pos = normalized.find(" ", next_start, min(next_start + 30, end))
            if space_pos != -1:
                next_start = space_pos + 1
        start = next_start

    return chunks


def _build_document_key(
    *,
    doc_type: str,
    source_id: str,
    scholarship_id: str | None,
    title: str,
) -> str:
    raw = "|".join(
        [
            doc_type.strip().upper(),
            source_id.strip(),
            (scholarship_id or "").strip(),
            title.strip().casefold(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _compute_content_hash(
    *,
    normalized_content: str,
    source_url: str,
    last_verified_at: datetime | None,
) -> str:
    verified_iso = last_verified_at.isoformat() if last_verified_at else ""
    raw = f"{normalized_content}\n---\n{source_url}\n---\n{verified_iso}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def ingest_knowledge_document(
    payload: KnowledgeIngestRequest,
    *,
    actor_id: str,
) -> dict:
    """
    Validate source verification & ownership, chunk content with overlap,
    deduplicate identical re-ingestions, and safely replace outdated chunks.
    """
    source = get_source_by_id(payload.source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Referenced scholarship source not found",
        )

    source_verification = source.get("verification_status") or "UNVERIFIED"
    if source_verification != "VERIFIED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Only VERIFIED sources can be ingested into the knowledge base "
                f"(source status is {source_verification})."
            ),
        )

    scholarship = None
    if payload.scholarship_id:
        scholarship = get_scholarship_by_id(payload.scholarship_id)
        if scholarship is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced scholarship not found",
            )

        linked_source_id = scholarship.get("source_id")
        if linked_source_id and linked_source_id != payload.source_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Scholarship does not belong to the specified source",
            )

        sch_verification = scholarship.get("verification_status") or "UNVERIFIED"
        if sch_verification != "VERIFIED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Only VERIFIED scholarships can be ingested into the knowledge base "
                    f"(scholarship verification status is {sch_verification})."
                ),
            )

    source_url = (payload.source_url or source.get("official_url") or "").strip()
    if not source_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid official source URL is required for ingestion",
        )

    # Keep verification timestamps strictly grounded in MongoDB records or explicit admin input.
    last_verified_at = (
        payload.last_verified_at
        or (scholarship.get("last_verified_at") if scholarship else None)
        or source.get("last_checked_at")
        or source.get("last_successful_collection_at")
    )

    normalized_content = _normalize_text(payload.content)
    chunks = chunk_text(
        normalized_content,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
    )
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document content produced no indexable text chunks",
        )

    document_key = _build_document_key(
        doc_type=payload.doc_type.value,
        source_id=payload.source_id,
        scholarship_id=payload.scholarship_id,
        title=payload.title,
    )
    content_hash = _compute_content_hash(
        normalized_content=normalized_content,
        source_url=source_url,
        last_verified_at=last_verified_at,
    )

    existing_active = get_active_chunks_by_document_key(document_key)
    if existing_active and existing_active[0].get("content_hash") == content_hash and len(existing_active) == len(chunks):
        return {
            "status": "UNCHANGED",
            "document_key": document_key,
            "chunks_created": 0,
            "chunks_deactivated": 0,
            "total_chunks": len(existing_active),
            "source_id": payload.source_id,
            "source_name": source["name"],
            "verification_status": "VERIFIED",
            "last_verified_at": existing_active[0].get("last_verified_at"),
        }

    chunks_deactivated = 0
    if existing_active:
        chunks_deactivated = deactivate_chunks_by_document_key(document_key)

    now = datetime.now(timezone.utc)
    total_chunks = len(chunks)
    new_docs = [
        {
            "document_key": document_key,
            "content_hash": content_hash,
            "doc_type": payload.doc_type.value,
            "title": payload.title.strip(),
            "content": piece,
            "chunk_index": idx,
            "total_chunks": total_chunks,
            "scholarship_id": payload.scholarship_id,
            "source_id": payload.source_id,
            "source_name": source["name"],
            "source_url": source_url,
            "verification_status": "VERIFIED",
            "last_verified_at": last_verified_at,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        for idx, piece in enumerate(chunks)
    ]

    inserted = insert_knowledge_chunks(new_docs)
    result_status = "UPDATED" if chunks_deactivated > 0 else "INGESTED"

    create_audit_log(
        actor_id=actor_id,
        action=(
            "KNOWLEDGE_DOCUMENT_UPDATED"
            if result_status == "UPDATED"
            else "KNOWLEDGE_DOCUMENT_INGESTED"
        ),
        entity_type="AI_KNOWLEDGE_DOCUMENT",
        entity_id=document_key,
        metadata={
            "doc_type": payload.doc_type.value,
            "source_id": payload.source_id,
            "scholarship_id": payload.scholarship_id,
            "chunks_created": len(inserted),
            "chunks_deactivated": chunks_deactivated,
        },
    )

    return {
        "status": result_status,
        "document_key": document_key,
        "chunks_created": len(inserted),
        "chunks_deactivated": chunks_deactivated,
        "total_chunks": total_chunks,
        "source_id": payload.source_id,
        "source_name": source["name"],
        "verification_status": "VERIFIED",
        "last_verified_at": last_verified_at,
    }
