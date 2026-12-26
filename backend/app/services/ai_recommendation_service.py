from datetime import date, datetime, timezone
import hashlib
import logging
import re
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status

from app.core.config import settings
from app.db.mongodb import database
from app.repositories.ai_recommendation_repository import (
    get_cached_recommendations,
    upsert_cached_recommendations,
)
from app.repositories.scholarship_repository import scholarships_collection
from app.schemas.ai import AiRecommendationsResponse, RecommendationItem
from app.schemas.eligibility import EligibilityStatus
from app.services.eligibility_service import evaluate_eligibility
from app.services.groq_client import GroqClient, GroqServiceError, get_groq_client
from app.services.rag_service import retrieve_verified_knowledge

logger = logging.getLogger("eduscholar.recommendations")

students_collection = database["students"]

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_RECOMMENDATION_DISCLAIMER = (
    "These recommendations use rule-based eligibility checks first, followed by "
    "deterministic relevance ranking. Final eligibility and awards are determined "
    "by each scholarship provider."
)

_RULE_WEIGHTS = {
    "course": 0.16,
    "education_level": 0.14,
    "state": 0.14,
    "max_family_income": 0.10,
    "min_percentage": 0.10,
    "category": 0.08,
    "district": 0.06,
    "gender": 0.05,
    "academic_year": 0.05,
    "institution_type": 0.05,
}

_STATUS_MAP = {
    EligibilityStatus.MATCHED.value: ("ELIGIBLE", 0),
    EligibilityStatus.INCOMPLETE.value: ("INCOMPLETE", 1),
    EligibilityStatus.UNMATCHED.value: ("UNMATCHED", 2),
}


def _to_utc(dt: datetime | str | None) -> datetime | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        raw = dt.strip()
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _to_date(val: date | datetime | str | None) -> date | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        raw = val.strip()
        if not raw:
            return None
        try:
            return date.fromisoformat(raw[:10])
        except ValueError:
            try:
                return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
            except ValueError:
                return None
    return None


def _today_ist() -> date:
    try:
        tz = ZoneInfo(settings.TIMEZONE)
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")
    return datetime.now(tz).date()


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if len(tok) > 1}


def _get_student_for_user(user_id: str) -> dict:
    student = students_collection.find_one({"user_id": user_id})
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found. Please create your profile first.",
        )
    return student


def _get_candidate_scholarships() -> list[dict]:
    """Return unique published, non-archived scholarships strictly from MongoDB."""
    raw = list(
        scholarships_collection.find(
            {"is_published": True, "is_archived": {"$ne": True}}
        )
    )
    seen_ids: set[str] = set()
    unique: list[dict] = []
    for doc in raw:
        sch_id = str(doc["_id"])
        if sch_id not in seen_ids:
            seen_ids.add(sch_id)
            unique.append(doc)
    return unique


def _compute_catalog_fingerprint(scholarships: list[dict]) -> str:
    parts = sorted(
        f"{str(s['_id'])}|{_to_utc(s.get('updated_at')).isoformat() if s.get('updated_at') else ''}|"
        f"{s.get('verification_status') or 'UNVERIFIED'}|"
        f"{_to_date(s.get('application_deadline')).isoformat() if s.get('application_deadline') else ''}"
        for s in scholarships
    )
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _collect_verified_knowledge_boost_ids(student: dict) -> set[str]:
    """Single read-only call to existing verified-only RAG retrieval for relevance boosting."""
    query_parts = [
        str(student.get(field) or "").strip()
        for field in ("course", "education_level", "state", "district", "category")
    ]
    profile_query = " ".join(part for part in query_parts if part)
    if not profile_query:
        return set()

    try:
        hits = retrieve_verified_knowledge(
            profile_query,
            top_k=20,
            preferred_state=student.get("state"),
            preferred_category=student.get("category"),
        )
    except Exception:
        return set()

    return {hit.scholarship_id for hit in hits if hit.scholarship_id}


def _compute_relevance_score(
    *,
    eligibility_status: str,
    evaluation: dict,
    student: dict,
    scholarship: dict,
    deadline_date: date | None,
    today_ist: date,
    has_verified_knowledge: bool,
) -> float | None:
    """
    Deterministic relevance scoring.
    Ineligible (UNMATCHED) records ALWAYS return None so relevance never competes with eligibility.
    """
    if eligibility_status == "UNMATCHED":
        return None

    score = 0.35 if eligibility_status == "ELIGIBLE" else 0.20

    # Weight satisfied mandatory rules
    for rule_name in evaluation.get("matched_rules") or []:
        score += _RULE_WEIGHTS.get(rule_name, 0.03)

    # Profile-to-scholarship lexical alignment (course, level, state, category)
    profile_tokens = (
        _tokenize(student.get("course"))
        | _tokenize(student.get("education_level"))
        | _tokenize(student.get("category"))
        | _tokenize(student.get("state"))
        | _tokenize(student.get("district"))
    )
    sch_tokens = (
        _tokenize(scholarship.get("title"))
        | _tokenize(scholarship.get("description"))
        | _tokenize(scholarship.get("category"))
        | _tokenize(scholarship.get("education_level"))
        | _tokenize(scholarship.get("state"))
    )
    if profile_tokens and sch_tokens:
        overlap_ratio = len(profile_tokens & sch_tokens) / max(1, len(profile_tokens))
        score += min(0.12, overlap_ratio * 0.12)

    # Verification & grounded knowledge bonus
    is_verified = (scholarship.get("verification_status") or "UNVERIFIED") == "VERIFIED"
    if is_verified:
        score += 0.08
    if has_verified_knowledge:
        score += 0.05

    # Deadline urgency (Asia/Kolkata calendar date)
    if deadline_date is not None:
        days_left = (deadline_date - today_ist).days
        if days_left < 0:
            score -= 0.25
        elif days_left <= 7:
            score += 0.12
        elif days_left <= 30:
            score += 0.08
        else:
            score += 0.04

    if eligibility_status == "ELIGIBLE":
        score = max(0.10, min(0.99, score))
    else:
        # Keep INCOMPLETE scores capped below top ELIGIBLE bands.
        score = max(0.05, min(0.79, score))

    return round(score, 2)


def _build_deterministic_explanation(
    *,
    eligibility_status: str,
    evaluation: dict,
    scholarship: dict,
    deadline_date: date | None,
    today_ist: date,
    has_verified_knowledge: bool,
) -> str:
    matched = evaluation.get("matched_rules") or []
    missing = evaluation.get("missing_fields") or []
    failed = evaluation.get("failed_rules") or []

    parts: list[str] = []
    if eligibility_status == "ELIGIBLE":
        if matched:
            parts.append(
                f"Eligible: satisfies all evaluated criteria ({', '.join(matched)})."
            )
        else:
            parts.append(
                "Eligible: no disqualifying mandatory criteria failed against your profile."
            )
    elif eligibility_status == "INCOMPLETE":
        if missing:
            parts.append(
                f"Profile incomplete: please add {', '.join(missing)} to confirm eligibility."
            )
        else:
            parts.append("Profile incomplete: additional profile information is required.")
        if matched:
            parts.append(f"Matched so far: {', '.join(matched)}.")
    else:
        if failed:
            parts.append(
                f"Not eligible: failed mandatory criteria ({', '.join(failed)})."
            )
        else:
            parts.append("Not eligible based on your current student profile.")

    if deadline_date is not None:
        days_left = (deadline_date - today_ist).days
        if days_left < 0:
            parts.append("Application deadline has passed.")
        elif days_left == 0:
            parts.append("Deadline is today.")
        elif days_left <= 7:
            parts.append(f"Closing soon ({days_left} day(s) left).")

    if (scholarship.get("verification_status") or "UNVERIFIED") != "VERIFIED":
        parts.append("Record verification status is unverified; verify details on the official source.")
    elif has_verified_knowledge:
        parts.append("Supported by verified knowledge-base records.")

    return " ".join(parts)


def _maybe_polish_explanation_with_groq(
    *,
    item: dict,
    eligibility_status: str,
    groq_client: GroqClient,
) -> str:
    """Optional Groq explanation polish; never mutates eligibility, scores, or URLs."""
    try:
        completion = groq_client.chat_completion(
            [
                {
                    "role": "system",
                    "content": (
                        "Rewrite the provided scholarship match explanation in 1-2 clear, "
                        "concise sentences for a student in India. Do NOT change the "
                        "eligibility status, do NOT invent amounts, deadlines, URLs, or "
                        "new criteria, and do NOT declare ineligible scholarships eligible."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Title: {item['title']}\n"
                        f"Eligibility Status: {eligibility_status}\n"
                        f"Facts: {item['explanation']}"
                    ),
                },
            ],
            temperature=0.1,
            max_tokens=450,
        )
        if completion.finish_reason == "length":
            logger.info("Groq explanation truncated by max_tokens; keeping deterministic explanation.")
            return item["explanation"]
        polished = (completion.content or "").strip()
        return polished if polished else item["explanation"]
    except GroqServiceError:
        logger.info("Skipping Groq explanation polish; keeping deterministic explanation.")
        return item["explanation"]


def _deserialize_cached_item(raw: dict) -> RecommendationItem:
    return RecommendationItem(
        scholarship_id=raw["scholarship_id"],
        title=raw["title"],
        provider=raw["provider"],
        amount=raw.get("amount"),
        application_deadline=date.fromisoformat(raw["application_deadline"])
        if isinstance(raw.get("application_deadline"), str)
        else _to_date(raw.get("application_deadline")),
        eligibility_status=raw["eligibility_status"],
        relevance_score=raw.get("relevance_score"),
        explanation=raw["explanation"],
        official_url=raw.get("official_url"),
        application_url=raw.get("application_url"),
        last_verified=raw.get("last_verified"),
    )


def _serialize_item_for_cache(item: RecommendationItem) -> dict:
    return {
        "scholarship_id": item.scholarship_id,
        "title": item.title,
        "provider": item.provider,
        "amount": item.amount,
        "application_deadline": (
            item.application_deadline.isoformat() if item.application_deadline else None
        ),
        "eligibility_status": item.eligibility_status,
        "relevance_score": item.relevance_score,
        "explanation": item.explanation,
        "official_url": item.official_url,
        "application_url": item.application_url,
        "last_verified": item.last_verified,
    }


def _compute_and_cache_recommendations(
    *,
    student: dict,
    user_id: str,
    scholarships: list[dict],
    catalog_fingerprint: str,
    today_ist: date,
    refreshed: bool,
    groq_client: Optional[GroqClient] = None,
    enhance_explanations: bool = False,
) -> AiRecommendationsResponse:
    student_id = str(student["_id"])
    boosted_ids = _collect_verified_knowledge_boost_ids(student)

    ranked_entries: list[tuple[tuple, dict]] = []

    for sch in scholarships:
        sch_id = str(sch["_id"])
        evaluation = evaluate_eligibility(student, sch)
        raw_status = evaluation["status"]
        eligibility_status, tier = _STATUS_MAP.get(raw_status, ("INCOMPLETE", 1))

        deadline_date = _to_date(sch.get("application_deadline"))
        is_closed = deadline_date is not None and deadline_date < today_ist
        has_verified_kb = sch_id in boosted_ids

        relevance_score = _compute_relevance_score(
            eligibility_status=eligibility_status,
            evaluation=evaluation,
            student=student,
            scholarship=sch,
            deadline_date=deadline_date,
            today_ist=today_ist,
            has_verified_knowledge=has_verified_kb,
        )

        explanation = _build_deterministic_explanation(
            eligibility_status=eligibility_status,
            evaluation=evaluation,
            scholarship=sch,
            deadline_date=deadline_date,
            today_ist=today_ist,
            has_verified_knowledge=has_verified_kb,
        )

        # Never fabricate verification timestamps; only surface when explicitly VERIFIED.
        is_verified = (sch.get("verification_status") or "UNVERIFIED") == "VERIFIED"
        last_verified = _to_utc(sch.get("last_verified_at")) if is_verified else None

        entry = {
            "scholarship_id": sch_id,
            "title": sch["title"],
            "provider": sch["provider"],
            "amount": sch.get("amount"),
            "application_deadline": deadline_date,
            "eligibility_status": eligibility_status,
            "relevance_score": relevance_score,
            "explanation": explanation,
            "official_url": sch.get("official_url"),
            "application_url": sch.get("application_url"),
            "last_verified": last_verified,
        }

        sort_key = (
            tier,                                          # ELIGIBLE < INCOMPLETE < UNMATCHED
            1 if is_closed else 0,                         # Open before closed
            -(relevance_score if relevance_score is not None else -1.0),
            deadline_date.toordinal() if deadline_date else 9999999,
            sch_id,
        )
        ranked_entries.append((sort_key, entry))

    ranked_entries.sort(key=lambda pair: pair[0])

    # Optional Groq explanation refinement for top eligible items on explicit refresh only.
    if enhance_explanations and (groq_client is not None or settings.AI_ENABLED):
        client = groq_client or get_groq_client()
        polished_count = 0
        for _, entry in ranked_entries:
            if entry["eligibility_status"] != "ELIGIBLE" or polished_count >= 5:
                continue
            entry["explanation"] = _maybe_polish_explanation_with_groq(
                item=entry,
                eligibility_status=entry["eligibility_status"],
                groq_client=client,
            )
            polished_count += 1

    items = [RecommendationItem(**entry) for _, entry in ranked_entries]
    now = datetime.now(timezone.utc)
    # Match MongoDB BSON millisecond precision so live and cached timestamps match identically.
    generated_at = now.replace(microsecond=(now.microsecond // 1000) * 1000)

    upsert_cached_recommendations(
        student_id=student_id,
        user_id=user_id,
        generated_at=generated_at,
        profile_updated_at=_to_utc(student.get("updated_at")),
        catalog_fingerprint=catalog_fingerprint,
        computed_date_ist=today_ist.isoformat(),
        disclaimer=_RECOMMENDATION_DISCLAIMER,
        items=[_serialize_item_for_cache(item) for item in items],
    )

    return AiRecommendationsResponse(
        generated_at=generated_at,
        refreshed=refreshed,
        disclaimer=_RECOMMENDATION_DISCLAIMER,
        items=items,
    )


def get_student_recommendations(
    *,
    user_id: str,
    force_refresh: bool = False,
    groq_client: Optional[GroqClient] = None,
    enhance_explanations: bool = False,
) -> AiRecommendationsResponse:
    """
    Return eligibility-first scholarship recommendations for the authenticated student.
    Automatically recalculates when the student's profile, scholarship catalog, or IST day changes.
    """
    student = _get_student_for_user(user_id)
    student_id = str(student["_id"])
    scholarships = _get_candidate_scholarships()
    catalog_fingerprint = _compute_catalog_fingerprint(scholarships)
    today_ist = _today_ist()
    profile_updated_at = _to_utc(student.get("updated_at"))

    if not force_refresh:
        cached = get_cached_recommendations(student_id)
        if (
            cached is not None
            and cached.get("user_id") == user_id
            and _to_utc(cached.get("profile_updated_at")) == profile_updated_at
            and cached.get("catalog_fingerprint") == catalog_fingerprint
            and cached.get("computed_date_ist") == today_ist.isoformat()
        ):
            return AiRecommendationsResponse(
                generated_at=_to_utc(cached["generated_at"]),
                refreshed=False,
                disclaimer=cached.get("disclaimer") or _RECOMMENDATION_DISCLAIMER,
                items=[_deserialize_cached_item(i) for i in (cached.get("items") or [])],
            )

    return _compute_and_cache_recommendations(
        student=student,
        user_id=user_id,
        scholarships=scholarships,
        catalog_fingerprint=catalog_fingerprint,
        today_ist=today_ist,
        refreshed=force_refresh,
        groq_client=groq_client,
        enhance_explanations=enhance_explanations,
    )
