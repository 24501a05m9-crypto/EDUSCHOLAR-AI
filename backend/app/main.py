import asyncio
import logging
import re
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import OperationFailure

from app.core.config import settings
from app.core import metrics
from app.api.v1.router import api_router
from app.db.mongodb import (
    check_mongodb_connection,
    close_mongodb_connection,
)
from app.repositories.ai_repository import ensure_ai_knowledge_indexes
from app.services.notification_scheduler import notification_scheduler_loop

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_MONGO_URI_RE = re.compile(r"(mongodb(?:\+srv)?://)([^@\s]+@)", re.IGNORECASE)
_GROQ_KEY_RE = re.compile(r"\bgsk_[A-Za-z0-9_-]{8,}\b")


class SensitiveDataFilter(logging.Filter):
    """Redact credentials, MongoDB URIs, Groq keys, and bearer tokens from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            msg = _BEARER_RE.sub(r"\1[REDACTED]", record.msg)
            msg = _MONGO_URI_RE.sub(r"\1[REDACTED]@", msg)
            msg = _GROQ_KEY_RE.sub("gsk_[REDACTED]", msg)
            record.msg = msg
        return True


def _configure_logging() -> None:
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    redactor = SensitiveDataFilter()
    for handler in logging.getLogger().handlers:
        handler.addFilter(redactor)


_configure_logging()
logger = logging.getLogger("eduscholar")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Check MongoDB connection when FastAPI starts
    try:
        check_mongodb_connection()
        logger.info("MongoDB connected successfully.")
    except Exception:
        logger.exception("MongoDB connection failed during startup.")
        raise

    try:
        ensure_ai_knowledge_indexes()
    except OperationFailure as exc:
        if exc.code == 8000:
            logger.warning(
                "Skipping AI knowledge index initialization during startup due to insufficient database privileges (code=8000)."
            )
        else:
            raise

    stop_event = asyncio.Event()
    scheduler_task = None
    if settings.NOTIFICATION_SCHEDULER_ENABLED:
        scheduler_task = asyncio.create_task(notification_scheduler_loop(stop_event))

    yield

    if scheduler_task is not None:
        stop_event.set()
        try:
            await asyncio.wait_for(scheduler_task, timeout=5)
        except Exception:
            scheduler_task.cancel()

    # Close MongoDB connection when FastAPI stops
    close_mongodb_connection()
    logger.info("MongoDB connection closed.")


OPENAPI_TAGS = [
    {"name": "Root", "description": "API service metadata and status."},
    {"name": "Health", "description": "Database connectivity and readiness health check."},
    {"name": "Authentication", "description": "Registration, login, JWT refresh, and current-user identity. Public registration always assigns the STUDENT role."},
    {"name": "Students", "description": "Authenticated student profile creation, retrieval, and updates."},
    {"name": "Institutions", "description": "Public institution browsing and admin-only institution management."},
    {"name": "Scholarships", "description": "Scholarship discovery, search/filtering/sorting/pagination, and admin-only CRUD."},
    {"name": "Eligibility", "description": "Rule-based scholarship eligibility assessment (MATCHED, UNMATCHED, INCOMPLETE) and result history."},
    {"name": "Saved Scholarships", "description": "Student scholarship bookmarking with duplicate prevention."},
    {"name": "Applications", "description": "Student scholarship application submission, tracking, and withdrawal."},
    {"name": "Admin", "description": "Admin-only user management, application review, platform statistics, and audit logs."},
    {"name": "Scholarship Sources", "description": "Admin-only registry for managing official scholarship sources."},
    {"name": "Notifications", "description": "In-app notifications, email notification preferences, and admin delivery monitoring."},
    {"name": "AI Knowledge Base", "description": "Admin-only ingestion and management of verified knowledge documents for RAG retrieval."},
    {"name": "AI Assistant", "description": "Student-only stateless RAG chatbot powered by Groq using verified scholarship knowledge."},
    {"name": "Scholarship Collection", "description": "Admin-only official scholarship collection, CSV import, history monitoring, expiry checks, and review approval workflow."},
]

app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "REST API for **EduScholar AI**, a scholarship discovery, eligibility assessment, "
        "and application tracking platform for students in India.\n\n"
        "### Authentication\n"
        "- Obtain tokens via `POST /api/v1/auth/login`.\n"
        "- Click **Authorize** and supply `Bearer <access_token>` (or paste the access token).\n"
        "- Refresh expired access tokens via `POST /api/v1/auth/refresh`.\n"
        "- Roles: `STUDENT` and `ADMIN` (admin-only routes return `403 Forbidden` for students)."
    ),
    version=settings.APP_VERSION,
    openapi_tags=OPENAPI_TAGS,
    debug=settings.DEBUG and not settings.is_production,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["OPTIONS", "GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )

    path = request.url.path
    if not settings.is_production and path in ("/docs", "/redoc", "/docs/oauth2-redirect"):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: https://fastapi.tiangolo.com; frame-ancestors 'none'",
        )
    else:
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )

    if path.startswith(f"{settings.API_V1_PREFIX}/auth"):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Pragma", "no-cache")

    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if request.url.scheme == "https" or forwarded_proto == "https":
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
    return response


@app.middleware("http")
async def chat_metrics_middleware(request: Request, call_next):
    if request.method != "POST" or request.url.path != f"{settings.API_V1_PREFIX}/ai/chat":
        return await call_next(request)
    start, status = time.perf_counter(), 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        metrics.CHAT_REQUESTS.labels(str(status)).inc()
        metrics.CHAT_SECONDS.observe(time.perf_counter() - start)



@app.middleware("http")
async def active_users_middleware(request: Request, call_next):
    response = await call_next(request)
    if (request.method != "OPTIONS" and response.status_code < 400
            and request.url.path.startswith(settings.API_V1_PREFIX)):
        metrics.record_user(request.headers.get("authorization", ""))
    return response
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    detail = "Internal server error"
    if not settings.is_production and settings.DEBUG:
        detail = f"Internal server error: {type(exc).__name__}"
    return JSONResponse(
        status_code=500,
        content={"detail": detail},
    )


# Register API v1 routes
app.include_router(
    api_router,
    prefix=settings.API_V1_PREFIX,
)


@app.get(
    "/",
    tags=["Root"],
    summary="API root status",
    description="Return application name, running status, version, and environment.",
)
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME} API",
        "status": "running",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }


@app.get(
    f"{settings.API_V1_PREFIX}/health",
    tags=["Health"],
    summary="Health check",
    description="Verify MongoDB Atlas connectivity. Returns 503 if the database is unreachable.",
    responses={503: {"description": "Database unreachable"}},
)
async def health_check():
    try:
        check_mongodb_connection()

        return {
            "status": "healthy",
            "application": settings.APP_NAME,
            "environment": settings.ENVIRONMENT,
            "database": "connected",
        }

    except Exception as exc:
        logger.exception("Health check failed: database unreachable.")
        content = {
            "status": "unhealthy",
            "application": settings.APP_NAME,
            "environment": settings.ENVIRONMENT,
            "database": "disconnected",
        }
        if not settings.is_production and settings.DEBUG:
            content["error"] = type(exc).__name__
        return JSONResponse(status_code=503, content=content)