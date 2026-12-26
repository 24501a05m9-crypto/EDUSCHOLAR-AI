from fastapi import APIRouter
from app.api.v1 import (
    admin,
    ai,
    ai_knowledge,
    applications,
    auth,
    collection,
    eligibility,
    institutions,
    notifications,
    saved_scholarships,
    scholarships,
    sources,
    students,
)

api_router = APIRouter()

api_router.include_router(
    auth.router,
    prefix="/auth",
    tags=["Authentication"]
)

api_router.include_router(
    students.router,
    prefix="/students",
    tags=["Students"]
)

api_router.include_router(
    scholarships.router,
    prefix="/scholarships",
    tags=["Scholarships"]
)

api_router.include_router(
    institutions.router,
    prefix="/institutions",
    tags=["Institutions"],
)

api_router.include_router(
    eligibility.router,
    prefix="/eligibility",
    tags=["Eligibility"],
)

api_router.include_router(
    saved_scholarships.router,
    prefix="/saved-scholarships",
    tags=["Saved Scholarships"],
)

api_router.include_router(
    applications.router,
    prefix="/applications",
    tags=["Applications"],
)

api_router.include_router(
    admin.router,
    prefix="/admin",
    tags=["Admin"],
)

api_router.include_router(
    sources.router,
    prefix="/admin/sources",
    tags=["Scholarship Sources"],
)

api_router.include_router(
    notifications.router,
    prefix="/notifications",
    tags=["Notifications"],
)

api_router.include_router(
    ai_knowledge.router,
    prefix="/admin/ai/knowledge",
    tags=["AI Knowledge Base"],
)

api_router.include_router(
    ai.router,
    prefix="/ai",
    tags=["AI Assistant"],
)

api_router.include_router(
    collection.router,
    prefix="/admin/collection",
    tags=["Scholarship Collection"],
)