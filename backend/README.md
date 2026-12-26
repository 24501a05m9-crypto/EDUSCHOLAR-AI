# EduScholar AI – Backend API

FastAPI + MongoDB Atlas backend for **EduScholar AI**, a scholarship discovery, eligibility assessment, and application tracking platform for students in India.

## Project Overview

The backend enables students to register securely, manage academic profiles, discover and filter scholarships, evaluate eligibility (`MATCHED`, `UNMATCHED`, `INCOMPLETE`), bookmark scholarships, and submit/track/withdraw applications. Administrators manage institutions, scholarships, user statuses, application reviews, platform statistics, and append-only audit logs.

## Technology Stack

- **Python** 3.12
- **FastAPI** + **Uvicorn**
- **MongoDB Atlas** (`eduscholar_db`) via **PyMongo**
- **Pydantic v2** + **Pydantic Settings**
- **PyJWT** (access & refresh tokens) + **Argon2** (`pwdlib`)
- **Pytest** + **HTTPX**

## Installation & Setup

```powershell
cd "backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Environment Configuration

Copy `.env.example` to `.env` and fill in your credentials (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Key variables:
- `DATABASE_URL`: MongoDB Atlas URI (`mongodb+srv://...`)
- `MONGODB_DB_NAME`: Database name (default: `eduscholar_db`)
- `JWT_SECRET_KEY`: Random secret (>= 16 chars in dev, >= 32 non-placeholder chars in production)
- `CORS_ORIGINS`: Explicit JSON list of allowed frontend origins (no `"*"` in production)
- `ENVIRONMENT` / `DEBUG` / `LOG_LEVEL`: Set `ENVIRONMENT=production` and `DEBUG=false` in production

## Database Setup

No SQL migrations are required. MongoDB collections (`users`, `students`, `institutions`, `scholarships`, `eligibility_results`, `saved_scholarships`, `applications`, `audit_logs`) and all required unique/query indexes are automatically ensured by the repositories on startup.

To create an `ADMIN` account (public registration always assigns `STUDENT`):

```powershell
.\.venv\Scripts\python.exe admin_py.py
```

## Run Commands

Local development:
```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

Production startup (with production env vars set):
```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 --workers 2
```

Docker:
```powershell
docker build -t eduscholar-backend .
docker run --env-file .env -p 8000:8000 eduscholar-backend
```

## Test Commands

Tests run against an isolated database (`eduscholar_test_db`) configured in `tests/conftest.py` and clean up automatically:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## API Documentation Links (Development)

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **OpenAPI JSON:** `http://127.0.0.1:8000/openapi.json`

*(All three documentation routes are automatically disabled when `ENVIRONMENT=production`.)*

## Authentication Instructions

1. Register a student via `POST /api/v1/auth/register` (assigns `STUDENT` role).
2. Authenticate via `POST /api/v1/auth/login` to receive `access_token` and `refresh_token`.
3. Send protected requests with header: `Authorization: Bearer <access_token>`.
4. In Swagger UI, click **Authorize** and enter the access token.
5. Renew expired access tokens via `POST /api/v1/auth/refresh` with `{"refresh_token": "<refresh_token>"}`.
6. Admin-only routes require a user with role `ADMIN` (`403 Forbidden` for students).

## API Endpoint Groups (`/api/v1`)

- **Root / Health:** `GET /`, `GET /api/v1/health`
- **Authentication:** `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me`
- **Students:** `POST /students/profile`, `GET /students/profile`, `PUT /students/profile`
- **Institutions:** `GET /institutions/`, `GET /institutions/{institution_id}`, `POST /institutions/`, `PUT /institutions/{institution_id}`, `DELETE /institutions/{institution_id}`
- **Scholarships:** `GET /scholarships/`, `GET /scholarships/search`, `GET /scholarships/admin/all`, `GET /scholarships/{scholarship_id}`, `POST /scholarships/`, `PUT /scholarships/{scholarship_id}`, `DELETE /scholarships/{scholarship_id}`
- **Eligibility:** `POST /eligibility/check/{scholarship_id}`, `GET /eligibility/results`, `GET /eligibility/results/{result_id}`
- **Saved Scholarships:** `GET /saved-scholarships/`, `POST /saved-scholarships/{scholarship_id}`, `GET /saved-scholarships/{scholarship_id}/status`, `DELETE /saved-scholarships/{scholarship_id}`
- **Applications:** `POST /applications/`, `GET /applications/my`, `GET /applications/{application_id}`, `PUT /applications/{application_id}/withdraw`
- **Admin:** `GET /admin/users`, `GET /admin/users/{user_id}`, `PUT /admin/users/{user_id}/status`, `GET /admin/applications/`, `PUT /admin/applications/{application_id}/status`, `GET /admin/stats`, `GET /admin/audit-logs`
