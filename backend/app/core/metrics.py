import logging
import os
import secrets

from fastapi import APIRouter, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

CHAT_REQUESTS = Counter("eduscholar_chat_requests", "Chat requests", ["status"])
CHAT_SECONDS = Histogram("eduscholar_chat_seconds", "Chat response time",
                         buckets=(0.25, 0.5, 1, 2, 5, 10, 20, 30))
RAG_SEARCHES = Counter("eduscholar_rag_searches", "RAG searches", ["result"])
RAG_SECONDS = Histogram("eduscholar_rag_seconds", "RAG search time")
LLM_TOKENS = Counter("eduscholar_llm_tokens", "Groq tokens", ["type"])

router = APIRouter()


@router.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    token = os.getenv("METRICS_TOKEN", "").strip()
    scheme, _, given = request.headers.get("authorization", "").partition(" ")
    given = given.strip()
    if (not token or scheme.lower() != "bearer"
            or not secrets.compare_digest(given.encode(), token.encode())):
        logging.getLogger("eduscholar.metrics").warning(
            "Metrics denied: scheme=%r received_length=%d expected_length=%d",
            scheme[:10] if given else "none", len(given), len(token))
        raise HTTPException(status_code=401, headers={"WWW-Authenticate": "Bearer"})

    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)