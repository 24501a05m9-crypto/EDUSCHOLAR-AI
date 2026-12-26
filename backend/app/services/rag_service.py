from abc import ABC, abstractmethod
from collections import Counter
import math
import re
from typing import Optional

from app.repositories.ai_repository import get_verified_active_chunks
from app.repositories.scholarship_repository import get_scholarship_by_id
from app.repositories.source_repository import get_source_by_id
from app.schemas.ai_knowledge import KnowledgeDocType, RetrievalResult

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "how", "i", "in", "is", "it", "me", "my", "of", "on",
    "or", "the", "this", "to", "what", "when", "where", "which", "who",
    "will", "with", "you", "your",
}


def _tokenize(text: str) -> list[str]:
    return [
        tok
        for tok in _TOKEN_RE.findall((text or "").lower())
        if len(tok) > 1 and tok not in _STOPWORDS
    ]


def _build_excerpt(content: str, query_tokens: list[str], max_length: int = 600) -> str:
    text = (content or "").strip()
    if len(text) <= max_length:
        return text

    lower = text.lower()
    first_hit = -1
    for tok in query_tokens:
        idx = lower.find(tok)
        if idx != -1 and (first_hit == -1 or idx < first_hit):
            first_hit = idx

    if first_hit == -1:
        cut = text.rfind(" ", 0, max_length)
        return (text[: cut if cut > 0 else max_length]).strip() + "..."

    start = max(0, first_hit - max_length // 3)
    if start > 0:
        space_pos = text.find(" ", start)
        if space_pos != -1 and space_pos < first_hit:
            start = space_pos + 1

    end = min(len(text), start + max_length)
    if end < len(text):
        cut = text.rfind(" ", start, end)
        if cut > first_hit:
            end = cut

    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text) else ""
    return f"{prefix}{text[start:end].strip()}{suffix}"


class BaseKnowledgeRetriever(ABC):
    """Modular retriever interface so embeddings / Atlas Vector Search can plug in later."""

    @abstractmethod
    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 5,
        doc_types: Optional[list[KnowledgeDocType]] = None,
        scholarship_id: Optional[str] = None,
        source_id: Optional[str] = None,
        preferred_state: Optional[str] = None,
        preferred_category: Optional[str] = None,
    ) -> list[RetrievalResult]:
        raise NotImplementedError


def _filter_verified_eligible_chunks(chunks: list[dict]) -> tuple[list[dict], dict[str, dict]]:
    """
    Defense-in-depth verification filter:
    - Chunk must be active and explicitly VERIFIED (missing treated as UNVERIFIED).
    - Backing source must still exist and remain VERIFIED.
    - Linked scholarship (if any) must be published, not archived, and explicitly VERIFIED.
    """
    source_cache: dict[str, dict | None] = {}
    scholarship_cache: dict[str, dict | None] = {}
    eligible_chunks: list[dict] = []
    valid_scholarships: dict[str, dict] = {}

    for chunk in chunks:
        if chunk.get("is_active") is not True:
            continue
        if (chunk.get("verification_status") or "UNVERIFIED") != "VERIFIED":
            continue

        src_id = chunk.get("source_id")
        if not src_id:
            continue
        if src_id not in source_cache:
            source_cache[src_id] = get_source_by_id(src_id)
        source = source_cache[src_id]
        if source is None or (source.get("verification_status") or "UNVERIFIED") != "VERIFIED":
            continue

        sch_id = chunk.get("scholarship_id")
        if sch_id:
            if sch_id not in scholarship_cache:
                scholarship_cache[sch_id] = get_scholarship_by_id(sch_id)
            sch = scholarship_cache[sch_id]
            if (
                sch is None
                or sch.get("is_published") is not True
                or sch.get("is_archived") is True
                or (sch.get("verification_status") or "UNVERIFIED") != "VERIFIED"
            ):
                continue
            valid_scholarships[sch_id] = sch

        eligible_chunks.append(chunk)

    return eligible_chunks, valid_scholarships


class KeywordKnowledgeRetriever(BaseKnowledgeRetriever):
    """
    Verified-only keyword retriever with TF-IDF-style scoring and metadata boosts.
    All returned citations come strictly from MongoDB records.
    """

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 5,
        doc_types: Optional[list[KnowledgeDocType]] = None,
        scholarship_id: Optional[str] = None,
        source_id: Optional[str] = None,
        preferred_state: Optional[str] = None,
        preferred_category: Optional[str] = None,
    ) -> list[RetrievalResult]:
        if top_k <= 0:
            return []

        query_text = (query or "").strip().lower()
        query_tokens = _tokenize(query_text)
        if not query_tokens:
            return []

        raw_chunks = get_verified_active_chunks(
            doc_types=[dt.value for dt in doc_types] if doc_types else None,
            scholarship_id=scholarship_id,
            source_id=source_id,
        )
        chunks, valid_scholarships = _filter_verified_eligible_chunks(raw_chunks)
        if not chunks:
            return []

        # Compute document frequency for simple IDF weighting
        doc_tokens_list = [
            _tokenize(f"{c.get('title', '')} {c.get('content', '')} {c.get('source_name', '')}")
            for c in chunks
        ]
        n_docs = len(chunks)
        df: Counter[str] = Counter()
        for tokens in doc_tokens_list:
            for unique_tok in set(tokens):
                df[unique_tok] += 1

        unique_query_tokens = set(query_tokens)
        scored: list[tuple[float, dict]] = []

        for chunk, tokens in zip(chunks, doc_tokens_list):
            if not tokens:
                continue

            tf = Counter(tokens)
            title_tokens = set(_tokenize(chunk.get("title", "")))
            score = 0.0

            for tok in unique_query_tokens:
                count = tf.get(tok, 0)
                if count > 0:
                    idf = math.log((n_docs + 1) / (df.get(tok, 0) + 1)) + 1.0
                    score += (1.0 + math.log(count)) * idf
                if tok in title_tokens:
                    score += 1.5

            if score <= 0.0:
                continue

            # Exact phrase boost
            combined_lower = f"{chunk.get('title', '')} {chunk.get('content', '')}".lower()
            if len(query_text) >= 4 and query_text in combined_lower:
                score += 2.5

            # Metadata-based relevance boosting
            sch_id = chunk.get("scholarship_id")
            if scholarship_id and sch_id == scholarship_id:
                score += 2.0

            sch = valid_scholarships.get(sch_id) if sch_id else None
            if sch:
                if preferred_state and (sch.get("state") or "").strip().lower() == preferred_state.strip().lower():
                    score += 1.25
                if preferred_category and (sch.get("category") or "").strip().lower() == preferred_category.strip().lower():
                    score += 1.0

            doc_type = chunk.get("doc_type")
            if doc_type == KnowledgeDocType.REQUIRED_DOCUMENTS.value and "document" in unique_query_tokens:
                score += 1.5
            elif doc_type == KnowledgeDocType.APPLICATION_INSTRUCTION.value and (
                "apply" in unique_query_tokens or "application" in unique_query_tokens
            ):
                score += 1.5
            elif doc_type == KnowledgeDocType.FAQ.value and "faq" in unique_query_tokens:
                score += 1.0

            scored.append((round(score, 4), chunk))

        scored.sort(key=lambda item: item[0], reverse=True)

        results: list[RetrievalResult] = []
        seen_dedupe_keys: set[tuple[str, str]] = set()
        seen_excerpts: set[tuple[str, str]] = set()

        for score, chunk in scored:
            excerpt = _build_excerpt(chunk.get("content", ""), query_tokens)
            dedupe_key = (
                str(chunk.get("document_key") or chunk.get("_id")),
                str(chunk.get("chunk_index", 0)),
            )
            excerpt_key = (chunk["title"].strip().casefold(), excerpt.casefold())
            if dedupe_key in seen_dedupe_keys or excerpt_key in seen_excerpts:
                continue

            seen_dedupe_keys.add(dedupe_key)
            seen_excerpts.add(excerpt_key)

            results.append(
                RetrievalResult(
                    document_id=str(chunk["_id"]),
                    doc_type=KnowledgeDocType(chunk["doc_type"]),
                    title=chunk["title"],
                    source_id=chunk["source_id"],
                    source_name=chunk["source_name"],
                    source_url=chunk["source_url"],
                    supporting_excerpt=excerpt,
                    last_verified_at=chunk.get("last_verified_at"),
                    scholarship_id=chunk.get("scholarship_id"),
                    score=score,
                    chunk_index=chunk["chunk_index"],
                    total_chunks=chunk["total_chunks"],
                )
            )
            if len(results) >= top_k:
                break

        return results


_default_retriever: BaseKnowledgeRetriever = KeywordKnowledgeRetriever()


def retrieve_verified_knowledge(
    query: str,
    *,
    top_k: int = 5,
    doc_types: Optional[list[KnowledgeDocType]] = None,
    scholarship_id: Optional[str] = None,
    source_id: Optional[str] = None,
    preferred_state: Optional[str] = None,
    preferred_category: Optional[str] = None,
    retriever: Optional[BaseKnowledgeRetriever] = None,
) -> list[RetrievalResult]:
    """Retrieve grounded, verified-only scholarship knowledge chunks with DB citations."""
    active_retriever = retriever or _default_retriever
    return active_retriever.retrieve(
        query,
        top_k=top_k,
        doc_types=doc_types,
        scholarship_id=scholarship_id,
        source_id=source_id,
        preferred_state=preferred_state,
        preferred_category=preferred_category,
    )
