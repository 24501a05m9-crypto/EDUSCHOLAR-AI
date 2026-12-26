import csv
from datetime import date, datetime, timezone
import hashlib
import io
import json
import logging
import re
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from bson import ObjectId
from fastapi import HTTPException, status
import httpx

from app.core.config import settings
from app.repositories.audit_repository import create_audit_log
from app.repositories.collection_repository import (
    create_collection_run,
    finalize_collection_run,
    get_review_item_by_id,
    mark_review_item,
    serialize_collection_run,
    serialize_review_item,
    upsert_pending_review_item,
)
from app.repositories.scholarship_repository import (
    create_scholarship,
    get_scholarship_by_id,
    scholarships_collection,
    serialize_scholarship,
    update_scholarship,
)
from app.repositories.source_repository import (
    get_source_by_id,
    sources_collection,
)
from app.schemas.collection import ReviewApproveRequest
from app.services.collectors import CollectorError, fetch_source_records
from app.services.notification_service import notify_students_for_published_scholarship
from app.services.rag_sync_service import (
    deactivate_scholarship_knowledge,
    sync_scholarship_to_rag,
)

logger = logging.getLogger("eduscholar.collection")

MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_CSV_ROWS = 500


def _norm_key(val: str | None) -> str:
    return re.sub(r"\s+", " ", (val or "").strip().casefold())


def _norm_url(val: str | None) -> str:
    return (val or "").strip().rstrip("/").casefold()


def _build_dedupe_key(title: str, provider: str | None, official_url: str | None) -> str:
    base = f"{_norm_key(title)}|{_norm_key(provider)}|{_norm_url(official_url)}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def _compute_record_hash(data: dict[str, Any]) -> str:
    serialized = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _is_valid_http_url(url: str | None) -> bool:
    if not url:
        return False
    parsed = urlparse(url.strip())
    return (
        parsed.scheme.lower() in ("http", "https")
        and bool(parsed.netloc)
        and not parsed.username
        and not parsed.password
    )


def _today_ist() -> date:
    try:
        return datetime.now(ZoneInfo(settings.TIMEZONE)).date()
    except Exception:
        return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def _find_matching_scholarship(
    *,
    title: str,
    provider: str | None,
    official_url: str | None,
) -> dict | None:
    if official_url:
        norm = official_url.strip().rstrip("/")
        match = scholarships_collection.find_one(
            {"official_url": {"$regex": f"^{re.escape(norm)}/?$", "$options": "i"}}
        )
        if match:
            return match

    match = scholarships_collection.find_one(
        {
            "title": {"$regex": f"^{re.escape(title.strip())}$", "$options": "i"},
            **(
                {"provider": {"$regex": f"^{re.escape(provider.strip())}$", "$options": "i"}}
                if provider
                else {}
            ),
        }
    )
    return match


def _validate_extracted_record(record: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    title = (record.get("title") or "").strip()
    if len(title) < 3:
        issues.append("Title missing or shorter than 3 characters")
    if not (record.get("provider") or "").strip():
        issues.append("Provider is missing")
    if not (record.get("description") or "").strip():
        issues.append("Description is missing")
    if record.get("amount") is None:
        issues.append("Amount not stated in source (must be verified manually before publishing)")
    if record.get("application_deadline") is None:
        issues.append("Application deadline not stated in source")
    elif record["application_deadline"] < _today_ist():
        issues.append("Application deadline has already passed")
    if not _is_valid_http_url(record.get("official_url")):
        issues.append("Valid official URL is missing")
    return issues


def _serialize_extracted_dates(record: dict[str, Any]) -> dict[str, Any]:
    out = record.copy()
    for field in ("application_start_date", "application_deadline"):
        val = out.get(field)
        if isinstance(val, (date, datetime)):
            out[field] = val.isoformat()[:10]
    return out


def _can_auto_publish(
    source: dict,
    record: dict[str, Any],
    issues: list[str],
    matched: dict | None,
) -> bool:
    """
    Ultra-strict auto-publish gate:
    - Disabled by default (COLLECTION_AUTO_PUBLISH_ENABLED=false).
    - Requires VERIFIED source using structured OFFICIAL_API only.
    - Zero validation issues, valid official URL on the same domain, and NO conflict with existing record.
    """
    if not settings.COLLECTION_AUTO_PUBLISH_ENABLED:
        return False
    if matched is not None:
        return False
    if issues:
        return False
    if (source.get("verification_status") or "UNVERIFIED") != "VERIFIED":
        return False
    if source.get("collection_method") != "OFFICIAL_API":
        return False
    src_host = (urlparse(source.get("official_url") or "").hostname or "").lower()
    rec_host = (urlparse(record.get("official_url") or "").hostname or "").lower()
    if not src_host or not rec_host or (rec_host != src_host and not rec_host.endswith(f".{src_host}")):
        return False
    return True


def _stage_records(
    *,
    source: dict,
    raw_records: list[dict[str, Any]],
    run_id: str,
    actor_id: str | None,
) -> dict[str, Any]:
    source_id = str(source["_id"])
    source_name = source["name"]
    source_url = source["official_url"]

    staged = 0
    updated = 0
    skipped = 0
    failed = 0
    duplicates = 0
    errors: list[str] = []

    for idx, raw in enumerate(raw_records, start=1):
        try:
            title = (raw.get("title") or "").strip()
            if not title:
                skipped += 1
                continue

            provider = (raw.get("provider") or "").strip() or None
            official_url = (raw.get("official_url") or source_url).strip()
            issues = _validate_extracted_record({**raw, "title": title, "provider": provider, "official_url": official_url})

            matched = _find_matching_scholarship(
                title=title,
                provider=provider,
                official_url=official_url,
            )
            matched_id = str(matched["_id"]) if matched else None

            if _can_auto_publish(source, raw, issues, matched):
                now = datetime.now(timezone.utc)
                created = create_scholarship(
                    {
                        "title": title[:200],
                        "provider": (provider or source_name)[:200],
                        "description": (raw.get("description") or f"Collected from {source_name}"),
                        "amount": float(raw["amount"]),
                        "category": raw.get("category"),
                        "education_level": raw.get("education_level"),
                        "state": raw.get("state"),
                        "official_url": official_url,
                        "application_url": raw.get("application_url") if _is_valid_http_url(raw.get("application_url")) else None,
                        "application_start_date": raw.get("application_start_date"),
                        "application_deadline": raw["application_deadline"],
                        "eligibility_criteria": raw.get("eligibility_criteria"),
                        "required_documents": raw.get("required_documents"),
                        "application_instructions": raw.get("application_instructions"),
                        "source_id": source_id,
                        "verification_status": "VERIFIED",
                        "last_verified_at": now,
                        "is_published": True,
                        "is_archived": False,
                    }
                )
                created_id = str(created["_id"])
                sync_scholarship_to_rag(created_id, actor_id=actor_id or "system")
                notify_students_for_published_scholarship(created)
                updated += 1
                continue

            # Determine change type without EVER overwriting existing VERIFIED records
            if matched is not None:
                duplicates += 1
                existing_deadline = matched.get("application_deadline")
                existing_deadline_iso = (
                    existing_deadline.date().isoformat()
                    if isinstance(existing_deadline, datetime)
                    else (str(existing_deadline) if existing_deadline else None)
                )
                new_deadline_val = raw.get("application_deadline")
                new_deadline_iso = (
                    new_deadline_val.isoformat()[:10]
                    if isinstance(new_deadline_val, (date, datetime))
                    else None
                )
                if new_deadline_iso and new_deadline_iso != existing_deadline_iso:
                    change_type = "UPDATE_CONFLICT"
                elif raw.get("amount") is not None and raw.get("amount") != matched.get("amount"):
                    change_type = "UPDATE_CONFLICT"
                else:
                    # Identical existing scholarship — skip flooding review queue
                    skipped += 1
                    continue
            else:
                change_type = "NEW"

            extracted_serialized = _serialize_extracted_dates(raw)
            dedupe_key = _build_dedupe_key(title, provider, official_url)
            content_hash = _compute_record_hash(extracted_serialized)

            outcome, _ = upsert_pending_review_item(
                dedupe_key=dedupe_key,
                content_hash=content_hash,
                source_id=source_id,
                source_name=source_name,
                source_url=source_url,
                collection_run_id=run_id,
                change_type=change_type,
                matched_scholarship_id=matched_id,
                extracted_data=extracted_serialized,
                validation_issues=issues,
                official_evidence_url=official_url,
                external_id=raw.get("external_id"),
            )
            if outcome == "CREATED":
                staged += 1
            elif outcome == "UPDATED":
                updated += 1
            else:
                duplicates += 1
                skipped += 1
        except Exception as exc:
            failed += 1
            errors.append(f"Row {idx}: {type(exc).__name__}: {str(exc)[:180]}")

    return {
        "records_fetched": len(raw_records),
        "records_staged": staged,
        "records_updated": updated,
        "records_skipped": skipped,
        "records_failed": failed,
        "duplicates_detected": duplicates,
        "errors": errors,
    }


def run_collection_for_source(
    source_id: str,
    *,
    trigger_type: str = "MANUAL",
    actor_id: str | None = None,
    transport: httpx.BaseTransport | None = None,
    skip_ssrf_check: bool = False,
) -> dict:
    source = get_source_by_id(source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scholarship source not found",
        )

    run = create_collection_run(
        source_id=source_id,
        source_name=source["name"],
        trigger_type=trigger_type,
        actor_id=actor_id,
    )
    run_id = str(run["_id"])
    started_at = run["started_at"]
    now = datetime.now(timezone.utc)

    if source.get("status") != "ACTIVE":
        done = finalize_collection_run(
            run_id,
            status="SKIPPED",
            started_at=started_at,
            notes=f"Source status is {source.get('status')}; skipped.",
        )
        return serialize_collection_run(done)

    try:
        raw_records = fetch_source_records(
            source,
            transport=transport,
            skip_ssrf_check=skip_ssrf_check,
        )
    except CollectorError as exc:
        final_status = "SKIPPED" if exc.blocked_by_policy else "FAILED"
        sources_collection.update_one(
            {"_id": ObjectId(source_id)},
            {
                "$set": {
                    "last_checked_at": now,
                    "last_error": exc.message[:500],
                    "updated_at": now,
                },
                "$inc": {"consecutive_failures": 0 if exc.blocked_by_policy else 1},
            },
        )
        done = finalize_collection_run(
            run_id,
            status=final_status,
            started_at=started_at,
            errors=[exc.message],
            notes=exc.message,
        )
        return serialize_collection_run(done)

    stats = _stage_records(
        source=source,
        raw_records=raw_records,
        run_id=run_id,
        actor_id=actor_id,
    )
    final_status = (
        "PARTIAL"
        if stats["records_failed"] > 0 and (stats["records_staged"] > 0 or stats["records_updated"] > 0)
        else ("FAILED" if stats["records_failed"] > 0 and stats["records_fetched"] > 0 else "SUCCESS")
    )

    sources_collection.update_one(
        {"_id": ObjectId(source_id)},
        {
            "$set": {
                "last_checked_at": now,
                "last_successful_collection_at": now,
                "consecutive_failures": 0,
                "last_error": None,
                "updated_at": now,
            }
        },
    )

    done = finalize_collection_run(
        run_id,
        status=final_status,
        started_at=started_at,
        **stats,
    )
    if actor_id:
        create_audit_log(
            actor_id=actor_id,
            action="COLLECTION_RUN_TRIGGERED",
            entity_type="SCHOLARSHIP_SOURCE",
            entity_id=source_id,
            metadata={
                "run_id": run_id,
                "status": final_status,
                "records_fetched": stats["records_fetched"],
                "records_staged": stats["records_staged"],
            },
        )
    return serialize_collection_run(done)


def run_collection_for_all_active_sources(
    *,
    trigger_type: str = "SCHEDULED",
    actor_id: str | None = None,
) -> list[dict]:
    query: dict[str, Any] = {
        "status": "ACTIVE",
        "collection_method": {"$ne": "MANUAL_IMPORT"},
    }
    if trigger_type == "SCHEDULED":
        query["auto_collect_enabled"] = True

    sources = list(sources_collection.find(query))
    results: list[dict] = []
    for src in sources:
        results.append(
            run_collection_for_source(
                str(src["_id"]),
                trigger_type=trigger_type,
                actor_id=actor_id,
            )
        )
    return results


def import_scholarships_from_csv(
    *,
    source_id: str,
    csv_bytes: bytes,
    actor_id: str,
) -> dict:
    """
    Admin-assisted CSV import: validates size/encoding/row count and stages rows
    into `scholarship_review_queue` as PENDING_REVIEW (never auto-publishes).
    """
    source = get_source_by_id(source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scholarship source not found",
        )
    if len(csv_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV file is empty",
        )
    if len(csv_bytes) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV file exceeds maximum allowed size ({MAX_CSV_BYTES // (1024 * 1024)} MB)",
        )

    try:
        decoded = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be UTF-8 encoded",
        ) from None

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames or "title" not in {f.strip().lower() for f in reader.fieldnames if f}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must include a header row with at least a 'title' column",
        )

    raw_records: list[dict[str, Any]] = []
    for idx, row in enumerate(reader, start=1):
        if idx > MAX_CSV_ROWS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"CSV exceeds maximum allowed row limit ({MAX_CSV_ROWS} rows)",
            )
        norm_row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        title = norm_row.get("title", "")
        if not title:
            continue

        amount_val = None
        if norm_row.get("amount"):
            try:
                parsed_amt = float(re.sub(r"[^\d.]", "", norm_row["amount"]))
                amount_val = parsed_amt if parsed_amt >= 0 else None
            except ValueError:
                amount_val = None

        deadline_val = None
        if norm_row.get("application_deadline"):
            try:
                deadline_val = date.fromisoformat(norm_row["application_deadline"][:10])
            except ValueError:
                deadline_val = None

        start_val = None
        if norm_row.get("application_start_date"):
            try:
                start_val = date.fromisoformat(norm_row["application_start_date"][:10])
            except ValueError:
                start_val = None

        req_docs = None
        if norm_row.get("required_documents"):
            req_docs = [d.strip() for d in norm_row["required_documents"].split(";") if d.strip()]

        raw_records.append(
            {
                "title": title,
                "provider": norm_row.get("provider") or source["organization"],
                "description": norm_row.get("description") or None,
                "amount": amount_val,
                "category": norm_row.get("category") or None,
                "education_level": norm_row.get("education_level") or None,
                "state": norm_row.get("state") or source.get("state") or None,
                "official_url": norm_row.get("official_url") or source["official_url"],
                "application_url": (
                    norm_row.get("application_url")
                    if _is_valid_http_url(norm_row.get("application_url"))
                    else None
                ),
                "application_start_date": start_val,
                "application_deadline": deadline_val,
                "required_documents": req_docs,
                "application_instructions": norm_row.get("application_instructions") or None,
            }
        )

    run = create_collection_run(
        source_id=source_id,
        source_name=source["name"],
        trigger_type="CSV_IMPORT",
        actor_id=actor_id,
    )
    run_id = str(run["_id"])
    stats = _stage_records(
        source=source,
        raw_records=raw_records,
        run_id=run_id,
        actor_id=actor_id,
    )
    done = finalize_collection_run(
        run_id,
        status="SUCCESS" if stats["records_failed"] == 0 else "PARTIAL",
        started_at=run["started_at"],
        **stats,
        notes="CSV import staged into admin review queue.",
    )
    create_audit_log(
        actor_id=actor_id,
        action="COLLECTION_CSV_IMPORTED",
        entity_type="SCHOLARSHIP_SOURCE",
        entity_id=source_id,
        metadata={"run_id": run_id, "records_staged": stats["records_staged"]},
    )
    return serialize_collection_run(done)


def approve_review_item(
    review_id: str,
    payload: ReviewApproveRequest,
    *,
    admin_id: str,
) -> dict:
    item = get_review_item_by_id(review_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review item not found",
        )
    if item.get("review_status") != "PENDING_REVIEW":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Review item is already {item.get('review_status')}",
        )

    source = get_source_by_id(item["source_id"])
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Backing source no longer exists",
        )

    extracted = dict(item.get("extracted_data") or {})
    overrides = payload.model_dump(exclude_unset=True, exclude={"publish", "review_notes"})
    merged = {**extracted, **overrides}

    title = (merged.get("title") or "").strip()
    provider = (merged.get("provider") or "").strip()
    description = (merged.get("description") or "").strip()
    amount = merged.get("amount")
    official_url = (merged.get("official_url") or item.get("source_url") or "").strip()
    raw_app_url = (merged.get("application_url") or "").strip()
    application_url = raw_app_url if raw_app_url else None
    if application_url is not None and not _is_valid_http_url(application_url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="application_url must be a valid http:// or https:// URL without embedded credentials",
        )
    deadline = merged.get("application_deadline")
    if isinstance(deadline, str) and deadline:
        try:
            deadline = date.fromisoformat(deadline[:10])
        except ValueError:
            deadline = None
    start_date = merged.get("application_start_date")
    if isinstance(start_date, str) and start_date:
        try:
            start_date = date.fromisoformat(start_date[:10])
        except ValueError:
            start_date = None

    missing: list[str] = []
    if len(title) < 3:
        missing.append("title")
    if len(provider) < 2:
        missing.append("provider")
    if not description:
        missing.append("description")
    if amount is None or float(amount) < 0:
        missing.append("amount")
    if deadline is None:
        missing.append("application_deadline")
    if not _is_valid_http_url(official_url):
        missing.append("official_url")
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot approve without required verified fields: {', '.join(missing)}",
        )

    now = datetime.now(timezone.utc)
    sch_fields: dict[str, Any] = {
        "title": title[:200],
        "provider": provider[:200],
        "description": description,
        "amount": float(amount),
        "category": merged.get("category"),
        "education_level": merged.get("education_level"),
        "state": merged.get("state"),
        "official_url": official_url,
        "application_url": application_url,
        "application_start_date": start_date,
        "application_deadline": deadline,
        "required_documents": merged.get("required_documents"),
        "application_instructions": merged.get("application_instructions"),
        "eligibility_criteria": merged.get("eligibility_criteria"),
        "source_id": item["source_id"],
        "verification_status": "VERIFIED",
        "last_verified_at": now,
        "is_published": bool(payload.publish),
        "is_archived": False,
    }

    matched_id = item.get("matched_scholarship_id")
    if matched_id and get_scholarship_by_id(matched_id) is not None:
        scholarship = update_scholarship(matched_id, sch_fields)
    else:
        scholarship = create_scholarship(sch_fields)
    scholarship_id = str(scholarship["_id"])

    marked = mark_review_item(
        review_id,
        review_status="APPROVED",
        reviewed_by=admin_id,
        review_notes=payload.review_notes,
        matched_scholarship_id=scholarship_id,
    )
    if marked is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Review item was already processed by another request",
        )

    create_audit_log(
        actor_id=admin_id,
        action="REVIEW_ITEM_APPROVED",
        entity_type="SCHOLARSHIP",
        entity_id=scholarship_id,
        metadata={
            "review_id": review_id,
            "source_id": item["source_id"],
            "published": bool(payload.publish),
        },
    )

    rag_result = sync_scholarship_to_rag(scholarship_id, actor_id=admin_id)
    if payload.publish:
        notify_students_for_published_scholarship(scholarship)

    return {
        "review_item": serialize_review_item(marked),
        "scholarship": serialize_scholarship(scholarship),
        "rag_sync": rag_result,
    }


def reject_review_item(
    review_id: str,
    *,
    review_notes: str,
    admin_id: str,
) -> dict:
    item = get_review_item_by_id(review_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review item not found",
        )
    if item.get("review_status") != "PENDING_REVIEW":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Review item is already {item.get('review_status')}",
        )

    marked = mark_review_item(
        review_id,
        review_status="REJECTED",
        reviewed_by=admin_id,
        review_notes=review_notes,
    )
    if marked is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Review item was already processed",
        )

    create_audit_log(
        actor_id=admin_id,
        action="REVIEW_ITEM_REJECTED",
        entity_type="SCHOLARSHIP_REVIEW",
        entity_id=review_id,
        metadata={"source_id": item["source_id"]},
    )
    return serialize_review_item(marked)


def expire_past_deadline_scholarships(*, actor_id: str = "system") -> dict[str, int]:
    """
    Archive published, non-archived scholarships whose application deadline has passed
    in Asia/Kolkata timezone and deactivate their RAG knowledge chunks.
    """
    today_ist = _today_ist()
    candidates = list(
        scholarships_collection.find(
            {"is_published": True, "is_archived": {"$ne": True}}
        )
    )
    archived = 0
    chunks_deactivated = 0
    now = datetime.now(timezone.utc)

    for sch in candidates:
        deadline = sch.get("application_deadline")
        if deadline is None:
            continue
        deadline_date = deadline.date() if isinstance(deadline, datetime) else deadline
        if isinstance(deadline_date, str):
            try:
                deadline_date = date.fromisoformat(deadline_date[:10])
            except ValueError:
                continue
        if deadline_date >= today_ist:
            continue

        sch_id = str(sch["_id"])
        scholarships_collection.update_one(
            {"_id": sch["_id"]},
            {
                "$set": {
                    "is_archived": True,
                    "expired_at": now,
                    "updated_at": now,
                }
            },
        )
        chunks_deactivated += deactivate_scholarship_knowledge(sch_id)
        archived += 1
        create_audit_log(
            actor_id=actor_id,
            action="SCHOLARSHIP_AUTO_ARCHIVED_EXPIRED",
            entity_type="SCHOLARSHIP",
            entity_id=sch_id,
            metadata={"deadline": deadline_date.isoformat()},
        )

    return {"checked": len(candidates), "archived": archived, "chunks_deactivated": chunks_deactivated}
