from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import settings
from app.core.dependencies import require_student
from app.core.rate_limit import enforce_rate_limit
from app.schemas.ai import (
    AiChatRequest,
    AiChatResponse,
    AiRecommendationsResponse,
    RecommendationRefreshRequest,
)
from app.services.ai_chat_service import answer_scholarship_question
from app.services.ai_recommendation_service import get_student_recommendations
from app.services.groq_client import GroqServiceError

router = APIRouter()


def _reject_student_id_param(request: Request) -> None:
    if "student_id" in request.query_params:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="student_id parameter is not permitted; recommendations use your authenticated account.",
        )


@router.post(
    "/chat",
    response_model=AiChatResponse,
    summary="Ask the EduScholar AI assistant (Student)",
    description=(
        "Stateless, RAG-grounded scholarship Q&A powered by Groq. Requires an "
        "authenticated STUDENT account. Answers specific scholarship facts strictly "
        "from verified MongoDB knowledge records and constructs citations from DB metadata."
    ),
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Student access required"},
        422: {"description": "Invalid request payload"},
        429: {"description": "Rate limit exceeded"},
        502: {"description": "AI provider returned an unexpected response"},
        503: {"description": "AI service disabled, unconfigured, or unavailable"},
        504: {"description": "AI service request timed out"},
    },
)
def chat_with_assistant(
    payload: AiChatRequest,
    current_user: dict = Depends(require_student),
):
    user_id = str(current_user["_id"])
    enforce_rate_limit(
        scope="ai_chat",
        identifier=user_id,
        max_requests=settings.RATE_LIMIT_AI_CHAT_MAX,
    )
    try:
        return answer_scholarship_question(
            user_id=user_id,
            message=payload.message,
            context=payload.context,
        )
    except GroqServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from None


@router.get(
    "/recommendations",
    response_model=AiRecommendationsResponse,
    summary="Get personalized scholarship recommendations (Student)",
    description=(
        "Return eligibility-first personalized recommendations for the authenticated "
        "student. Uses safe per-student caching and automatically recalculates when "
        "the student profile, published scholarship catalog, or IST calendar date changes."
    ),
    responses={
        400: {"description": "Disallowed student_id query parameter"},
        401: {"description": "Authentication required"},
        403: {"description": "Student access required"},
        404: {"description": "Student profile not found"},
    },
)
def get_recommendations(
    request: Request,
    current_user: dict = Depends(require_student),
):
    _reject_student_id_param(request)
    return get_student_recommendations(
        user_id=str(current_user["_id"]),
        force_refresh=False,
    )


@router.post(
    "/recommendations/refresh",
    response_model=AiRecommendationsResponse,
    summary="Refresh personalized scholarship recommendations (Student)",
    description=(
        "Force recomputation of eligibility-first recommendations for the authenticated "
        "student. Optionally refines explanations for top eligible matches via Groq when "
        "enabled, falling back safely to deterministic explanations."
    ),
    responses={
        400: {"description": "Disallowed student_id query parameter"},
        401: {"description": "Authentication required"},
        403: {"description": "Student access required"},
        404: {"description": "Student profile not found"},
    },
)
def refresh_recommendations(
    request: Request,
    payload: Optional[RecommendationRefreshRequest] = None,
    current_user: dict = Depends(require_student),
):
    _reject_student_id_param(request)
    return get_student_recommendations(
        user_id=str(current_user["_id"]),
        force_refresh=True,
        enhance_explanations=True,
    )
