import base64
import hashlib
import json
import os
import secrets
import threading
import time

from fastapi import APIRouter, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

CHAT_REQUESTS = Counter("eduscholar_chat_requests", "Chat requests", ["status"])
CHAT_SECONDS = Histogram("eduscholar_chat_seconds", "Chat response time",
                         buckets=(0.25, 0.5, 1, 2, 5, 10, 20, 30))
RAG_SEARCHES = Counter("eduscholar_rag_searches", "RAG searches", ["result"])
RAG_SECONDS = Histogram("eduscholar_rag_seconds", "RAG search time")
LLM_TOKENS = Counter("eduscholar_llm_tokens", "Groq tokens", ["type"])
ACTIVE_USERS = Gauge("eduscholar_active_users", "Users active in the last 5 minutes")

_last_seen = {}
_lock = threading.Lock()


def record_user(authorization: str):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return
    try:
        part = token.split(".")[1]
        data = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        user = str(data.get("sub", token))
    except Exception:
        return
    with _lock:
        _last_seen[hashlib.sha256(user.encode()).hexdigest()] = time.time()


def _count_users():
    cutoff = time.time() - 300
    with _lock:
        for key in [k for k, seen in _last_seen.items() if seen < cutoff]:
            del _last_seen[key]
        return len(_last_seen)


ACTIVE_USERS.set_function(_count_users)

router = APIRouter()


@router.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    token = os.getenv("METRICS_TOKEN", "").strip()
    scheme, _, given = request.headers.get("authorization", "").partition(" ")
    given = given.strip()
    if (not token or scheme.lower() != "bearer"
            or not secrets.compare_digest(given.encode(), token.encode())):
        raise HTTPException(status_code=401, headers={"WWW-Authenticate": "Bearer"})

    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)