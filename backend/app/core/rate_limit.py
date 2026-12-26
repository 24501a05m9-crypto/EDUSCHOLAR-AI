from datetime import datetime, timedelta, timezone
import hashlib
import math

from fastapi import HTTPException, Request, status
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.config import settings
from app.db.mongodb import database

rate_limits_collection = database["rate_limits"]

rate_limits_collection.create_index(
    "bucket_key",
    unique=True,
    name="unique_rate_limit_bucket",
)
rate_limits_collection.create_index(
    "expire_at",
    expireAfterSeconds=0,
    name="rate_limit_ttl_index",
)


def get_client_ip(request: Request) -> str:
    if settings.RATE_LIMIT_TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first_hop = forwarded.split(",")[0].strip()
            if first_hop:
                return first_hop[:100]
    if request.client and request.client.host:
        return request.client.host[:100]
    return "unknown"


def enforce_rate_limit(
    *,
    scope: str,
    identifier: str,
    max_requests: int,
    window_seconds: int | None = None,
) -> None:
    """
    Atomic MongoDB-backed fixed-window rate limiter (works safely across multiple workers/instances).
    Raises HTTP 429 with Retry-After when exceeded.
    """
    if not settings.RATE_LIMIT_ENABLED:
        return

    window = max(1, int(settings.RATE_LIMIT_WINDOW_SECONDS if window_seconds is None else window_seconds))
    limit = max(1, int(max_requests))

    now = datetime.now(timezone.utc)
    epoch = int(now.timestamp())
    window_start = (epoch // window) * window
    window_end = window_start + window
    retry_after = max(1, int(math.ceil(window_end - now.timestamp())))
    expire_at = datetime.fromtimestamp(window_end + window, tz=timezone.utc)

    # Hash identifier to avoid storing raw IPs or PII unnecessarily in rate_limits
    id_hash = hashlib.sha256(f"{scope}:{identifier}".encode("utf-8")).hexdigest()[:32]
    bucket_key = f"{scope}:{id_hash}:{window_start}"

    try:
        doc = rate_limits_collection.find_one_and_update(
            {"bucket_key": bucket_key},
            {
                "$inc": {"count": 1},
                "$setOnInsert": {
                    "scope": scope,
                    "bucket_key": bucket_key,
                    "expire_at": expire_at,
                },
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        doc = rate_limits_collection.find_one_and_update(
            {"bucket_key": bucket_key},
            {"$inc": {"count": 1}},
            return_document=ReturnDocument.AFTER,
        )

    count = int(doc.get("count", 1)) if doc else 1
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait and try again.",
            headers={"Retry-After": str(retry_after)},
        )
