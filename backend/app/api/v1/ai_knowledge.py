from math import ceil
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.dependencies import require_admin
from app.repositories.ai_repository import (
    deactivate_chunk_by_id,
    get_knowledge_doc_by_id,
    list_knowledge_docs,
    serialize_knowledge_doc,
)
from app.repositories.audit_repository import create_audit_log
from app.schemas.ai_knowledge import (
    KnowledgeDocType,
    KnowledgeDocumentResponse,
    KnowledgeIngestRequest,
    KnowledgeIngestResponse,
    PaginatedKnowledgeResponse,
)
from app.schemas.source import SourceVerificationStatus
from app.services.knowledge_ingestion_service import ingest_knowledge_document

router = APIRouter()


@router.post(
    "/ingest",
    response_model=KnowledgeIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest or update verified knowledge document (Admin)",
    description=(
        "Split a verified document into overlapping chunks and store it in "
        "`ai_knowledge_documents`. Rejects UNVERIFIED and UNDER_REVIEW sources "
        "or scholarships. Re-ingesting identical content returns `UNCHANGED`."
    ),
    responses={
        400: {"description": "Unverified source/scholarship or source mismatch"},
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Referenced source or scholarship not found"},
    },
)
def ingest_document(
    payload: KnowledgeIngestRequest,
    admin: dict = Depends(require_admin),
):
    return ingest_knowledge_document(payload, actor_id=str(admin["_id"]))


@router.get(
    "/",
    response_model=PaginatedKnowledgeResponse,
    summary="List knowledge base documents (Admin)",
    description="List chunked AI knowledge documents with filtering and pagination.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)
def list_documents(
    doc_type: Optional[KnowledgeDocType] = Query(default=None),
    source_id: Optional[str] = Query(default=None),
    scholarship_id: Optional[str] = Query(default=None),
    verification_status: Optional[SourceVerificationStatus] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: dict = Depends(require_admin),
):
    items, total = list_knowledge_docs(
        doc_type=doc_type.value if doc_type else None,
        source_id=source_id,
        scholarship_id=scholarship_id,
        verification_status=verification_status.value if verification_status else None,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return {
        "items": [serialize_knowledge_doc(doc) for doc in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get(
    "/{doc_id}",
    response_model=KnowledgeDocumentResponse,
    summary="Get knowledge base chunk by ID (Admin)",
    description="Retrieve a single AI knowledge chunk document by MongoDB ObjectId.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Knowledge document not found"},
    },
)
def get_document(
    doc_id: str,
    admin: dict = Depends(require_admin),
):
    doc = get_knowledge_doc_by_id(doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found",
        )
    return serialize_knowledge_doc(doc)


@router.delete(
    "/{doc_id}",
    summary="Deactivate knowledge base chunk (Admin)",
    description="Soft-deactivate a knowledge chunk so it is excluded from RAG retrieval while preserving audit history.",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Knowledge document not found"},
    },
)
def deactivate_document(
    doc_id: str,
    admin: dict = Depends(require_admin),
):
    updated = deactivate_chunk_by_id(doc_id)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found",
        )
    create_audit_log(
        actor_id=str(admin["_id"]),
        action="KNOWLEDGE_DOCUMENT_DEACTIVATED",
        entity_type="AI_KNOWLEDGE_DOCUMENT",
        entity_id=doc_id,
        metadata={"document_key": updated.get("document_key")},
    )
    return {"message": "Knowledge document deactivated successfully"}
